"""Live paper trading on Hyperliquid public market data (read-only, no keys).

One websocket subscribes to `trades` and `l2Book` per symbol. Messages are converted to the same
event dicts that `loop.replay` uses, so live and replay run identical code. Every event is also
written to a gzipped tape so a live session can be replayed byte-for-byte later.

Clock: the exchange timestamp of each book drives the snapshot time (`as_of = book.time`), so local
clock skew can never create a look-ahead. Context fields are stamped with the latest exchange time
seen for that symbol, never with the local clock.

Known limitation (paper only): stops are checked on book updates, so during a disconnect no stop
fires. A live deployment must also place exchange-side stop orders.

  PYTHONPATH=src python -m agent.live_feed --symbols BTC ETH HYPE SOL --minutes 60
"""
from __future__ import annotations

import argparse
import asyncio
import gzip
import json
import os
import ssl
import time
from pathlib import Path

from . import context_feed
from .config import load_config
from .jev_client import HttpJevClient, MockJevClient
from .loop import Agent, build_agent, handle_event

WS_URL = "wss://api.hyperliquid.xyz/ws"
BOOK_LEVELS = 10
# Hyperliquid trade side is the taker side: "B" = taker bought (buy aggression), "A" = taker sold.
SIDE = {"B": "buy", "A": "sell"}


def trade_events(msg: dict) -> list[dict]:
    out = []
    for t in sorted(msg["data"], key=lambda x: (x["time"], x["tid"])):
        side = SIDE.get(t["side"])
        if side is None:
            continue
        out.append({"type": "trade", "symbol": t["coin"], "ts": int(t["time"]),
                    "px": float(t["px"]), "sz": float(t["sz"]), "side": side})
    return out


def book_event(msg: dict) -> dict | None:
    d = msg["data"]
    bids, asks = d["levels"]
    if not bids or not asks:
        return None
    return {"type": "book", "symbol": d["coin"], "ts": int(d["time"]),
            "bids": [[float(l["px"]), float(l["sz"])] for l in bids[:BOOK_LEVELS]],
            "asks": [[float(l["px"]), float(l["sz"])] for l in asks[:BOOK_LEVELS]]}


class LiveRunner:
    def __init__(self, agent: Agent, symbols: list[str], tape_path: str, context_every_s: int = 900):
        self.agent = agent
        self.symbols = symbols
        self.tape = gzip.open(tape_path, "at")
        self.context_every_s = context_every_s
        self.last_exchange_ts: dict[str, int] = {}
        self.stats = {"trades": 0, "books": 0, "context": 0, "reconnects": 0, "errors": 0}

    def emit(self, e: dict) -> None:
        self.tape.write(json.dumps(e, separators=(",", ":")) + "\n")
        self.last_exchange_ts[e["symbol"]] = max(self.last_exchange_ts.get(e["symbol"], 0), e["ts"])
        try:
            handle_event(self.agent, e)
        except Exception as ex:  # one bad event must never kill the loop; journal it
            self.stats["errors"] += 1
            self.agent.journal.write("error", e["ts"], symbol=e["symbol"], error=f"{type(ex).__name__}: {ex}")

    async def context_loop(self, stop_at: float) -> None:
        while time.time() < stop_at:
            try:
                rows = await asyncio.to_thread(context_feed.fetch)
                for name, sym, val in rows:
                    if sym in self.symbols and sym in self.last_exchange_ts:
                        self.emit({"type": "context", "symbol": sym, "name": name, "value": round(val, 8),
                                   "ts": self.last_exchange_ts[sym]})
                        self.stats["context"] += 1
            except Exception as ex:
                self.stats["errors"] += 1
                self.agent.journal.write("error", int(time.time() * 1000), symbol="*", error=f"context: {ex}")
            wait = self.context_every_s if self.last_exchange_ts else 10
            await asyncio.sleep(max(0.0, min(wait, stop_at - time.time())))

    async def ws_loop(self, stop_at: float) -> None:
        import websockets

        ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE"))
        backoff = 1.0
        while time.time() < stop_at:
            try:
                async with websockets.connect(WS_URL, ssl=ctx, open_timeout=20, ping_interval=20) as ws:
                    for s in self.symbols:
                        await ws.send(json.dumps({"method": "subscribe", "subscription": {"type": "trades", "coin": s}}))
                        await ws.send(json.dumps({"method": "subscribe", "subscription": {"type": "l2Book", "coin": s}}))
                    backoff = 1.0
                    while time.time() < stop_at:
                        remaining = stop_at - time.time()
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, min(60, remaining)))
                        except asyncio.TimeoutError:
                            if time.time() >= stop_at:
                                break
                            raise
                        msg = json.loads(raw)
                        ch = msg.get("channel")
                        if ch == "trades":
                            for e in trade_events(msg):
                                self.emit(e)
                                self.stats["trades"] += 1
                        elif ch == "l2Book":
                            e = book_event(msg)
                            if e:
                                self.emit(e)
                                self.stats["books"] += 1
            except Exception as ex:
                self.stats["reconnects"] += 1
                self.agent.journal.write("error", int(time.time() * 1000), symbol="*", error=f"ws: {type(ex).__name__}: {ex}")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)

    async def run(self, minutes: float) -> dict:
        stop_at = time.time() + minutes * 60
        try:
            await asyncio.gather(self.ws_loop(stop_at), self.context_loop(stop_at))
        finally:
            self.tape.close()
        return self.stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTC", "ETH", "HYPE", "SOL"])
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--jev", choices=["mock", "http"], default="mock")
    ap.add_argument("--opus", action="store_true")
    ap.add_argument("--out", default="data/live")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    cfg = load_config()
    jev = MockJevClient() if a.jev == "mock" else HttpJevClient()
    esc = None
    if a.opus:
        from .escalation import OpusEscalator
        esc = OpusEscalator(cfg.escalation)
    agent = build_agent(cfg, [f"schemas/{s}.json" for s in a.symbols], jev, str(out / f"journal-{stamp}.jsonl"),
                        escalator=esc)
    runner = LiveRunner(agent, a.symbols, str(out / f"tape-{stamp}.jsonl.gz"))
    stats = asyncio.run(runner.run(a.minutes))
    m = agent.marks()
    print(json.dumps({"stats": stats, "equity": round(agent.portfolio.equity(m), 2),
                      "killed": agent.risk.killed()[0], "journal": str(out / f"journal-{stamp}.jsonl")}))


if __name__ == "__main__":
    main()
