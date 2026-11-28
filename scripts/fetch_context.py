"""Pull slow-moving research context from public APIs and emit `context` events (JSONL) that
agent.loop.replay / on_context consume. Every value carries its observation time, so the state
engine can reject anything newer than a snapshot.

Sources (no keys needed): Hyperliquid info API, DefiLlama stablecoins.
  python scripts/fetch_context.py >> data/context.jsonl
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

SYMBOLS = ("BTC", "ETH", "HYPE", "SOL", "AAVE", "ENA")
USDE_ID = 146  # DefiLlama stablecoin id for Ethena USDe


def _get(url: str, body: dict | None = None) -> object:
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json"},
                                 method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _chg(series: list[float], back: int) -> float:
    return series[-1] / series[-1 - back] - 1 if len(series) > back and series[-1 - back] else 0.0


def main() -> None:
    now = int(time.time() * 1000)
    out = []
    meta, ctxs = _get("https://api.hyperliquid.xyz/info", {"type": "metaAndAssetCtxs"})
    names = [u["name"] for u in meta["universe"]]
    for s in SYMBOLS:
        if s not in names:
            continue
        c = ctxs[names.index(s)]
        mark = float(c["markPx"])
        out += [
            ("funding_8h", s, float(c["funding"]) * 8),  # Hyperliquid funding is per hour
            ("oi_usd_m", s, float(c["openInterest"]) * mark / 1e6),
            ("vol24h_usd_m", s, float(c["dayNtlVlm"]) / 1e6),
        ]
    stable = _get("https://stablecoins.llama.fi/stablecoincharts/all")
    tot = [r["totalCirculatingUSD"].get("peggedUSD", 0.0) for r in stable]
    usde = [r["circulating"]["peggedUSD"] for r in _get(f"https://stablecoins.llama.fi/stablecoin/{USDE_ID}")["tokens"]]
    for s in SYMBOLS:
        out.append(("stable_supply_chg_7d", s, _chg(tot, 7)))
    out.append(("usde_supply_chg_7d", "ENA", _chg(usde, 7)))
    for name, sym, val in out:
        print(json.dumps({"type": "context", "symbol": sym, "name": name, "value": round(val, 8), "ts": now}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never emit partial garbage silently
        print(f"fetch_context failed: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
