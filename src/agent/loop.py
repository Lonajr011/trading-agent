"""The live loop. Per event:

  trade  -> state engine
  book   -> marks; bracket exits (stop / take / time) checked in CODE on every book
  candle -> snapshot -> Jev (one call, five questions) -> policy -> risk -> broker -> journal
  always -> risk.monitor (drawdown latch); if kill switch fired, flatten reduce-only

Paper mode only out of the box. Run:  python -m agent.loop --replay data/synthetic.jsonl
"""
from __future__ import annotations

import argparse
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from . import policy
from .broker import Broker, PaperBroker
from .config import Config, load_config
from .escalation import EscalationGate
from .jev_client import JevClient, JevUnavailable, MockJevClient
from .jev_schema import JevSchema, load_schema
from .journal import Journal
from .risk import RiskManager
from .state_engine import CausalityError, SnapshotTooLarge, StateEngine
from .types import BookLevel, ContextField, OrderBook, OrderIntent, Portfolio, Trade


@dataclass
class Agent:
    cfg: Config
    schemas: dict[str, JevSchema]
    jev: JevClient
    risk: RiskManager
    broker: Broker
    journal: Journal
    escalation: EscalationGate
    portfolio: Portfolio
    engines: dict[str, StateEngine] = field(default_factory=dict)
    books: dict[str, OrderBook] = field(default_factory=dict)
    context: dict[str, dict[str, ContextField]] = field(default_factory=dict)
    next_candle: dict[str, int] = field(default_factory=dict)
    recent_states: dict[str, list[str]] = field(default_factory=dict)

    def marks(self) -> dict[str, float]:
        return {s: (b.best_bid() + b.best_ask()) / 2 for s, b in self.books.items()}

    # ---- event handlers -------------------------------------------------
    def on_trade(self, symbol: str, t: Trade) -> None:
        self.engines.setdefault(symbol, StateEngine(symbol)).on_trade(t)

    def on_context(self, symbol: str, name: str, f: ContextField) -> None:
        self.context.setdefault(symbol, {})[name] = f

    def on_book(self, book: OrderBook, now_ms: int) -> None:
        s = book.symbol
        self.books[s] = book
        self.engines.setdefault(s, StateEngine(s))
        marks = self.marks()
        equity = self.portfolio.equity(marks)
        self.risk.monitor(self.portfolio, equity, now_ms)
        self.journal.write("mark", now_ms, symbol=s, mid=marks[s], equity=equity)

        if self.risk.flatten_requested or self.risk.killed()[0]:
            self._flatten_all(now_ms, "kill switch")
            return
        self._check_brackets(s, now_ms)

        nc = self.next_candle.setdefault(s, (now_ms // self.cfg.candle_ms + 1) * self.cfg.candle_ms)
        if now_ms >= nc:
            self.next_candle[s] = (now_ms // self.cfg.candle_ms + 1) * self.cfg.candle_ms
            self._decide(s, now_ms)

    # ---- decision -------------------------------------------------------
    def _decide(self, s: str, now_ms: int) -> None:
        schema = self.schemas.get(s)
        if schema is None:
            return
        did = uuid.uuid4().hex[:12]
        if not self.engines[s].warmed_up(now_ms):
            self.journal.write("decision", now_ms, id=did, symbol=s, action="hold", reason="warming up: <15m of tape")
            return
        marks = self.marks()
        try:
            snap = self.engines[s].snapshot(self.books[s], now_ms, self.portfolio, marks, self.context.get(s))
            state = snap.to_prompt()
        except (CausalityError, SnapshotTooLarge, ValueError) as e:
            self.journal.write("decision", now_ms, id=did, symbol=s, action="hold", reason=f"state error: {e}")
            return
        hist = self.recent_states.setdefault(s, [])
        hist.append(state)
        del hist[:-30]

        try:
            jd = self.jev.decide(state, schema)
        except JevUnavailable as e:
            self.journal.write("decision", now_ms, id=did, symbol=s, action="hold", reason=str(e), state=state)
            return

        equity = self.portfolio.equity(marks)
        res = policy.decide(snap, jd, schema, self.portfolio, equity, self.cfg.policy, self.cfg.costs, did)
        record = dict(id=did, symbol=s, state=state, schema_version=schema.version, mid=snap.mid,
                      jev=jd, action=res.action, reason=res.reason, p_raw=res.p_raw, p_cal=res.p_cal,
                      kelly_full=res.kelly_full, kelly_used=res.kelly_used,
                      tp_bps=schema.take_profit_bps, sl_bps=schema.stop_loss_bps,
                      horizon_min=schema.max_hold_minutes)

        if res.escalate:
            v = self.escalation.maybe_review(s, self._packet(s, schema), now_ms / 1000)
            record["escalation"] = v.model_dump() if v else "blocked/pending"
            if v and v.action in ("reduce", "flatten"):
                pos = self.portfolio.positions.get(s)
                if pos and pos.qty:
                    frac = 1.0 if v.action == "flatten" else v.reduce_fraction
                    self._submit(OrderIntent(s, "sell" if pos.qty > 0 else "buy", abs(pos.qty) * frac,
                                             True, f"opus {v.action}", did), now_ms)
        elif self.escalation.is_blocked(s, now_ms / 1000) and res.intent and not res.intent.reduce_only:
            record["reason"] = "blocked: awaiting escalation resume"
            self.journal.write("decision", now_ms, **record)
            return

        self.journal.write("decision", now_ms, **record)
        if res.intent:
            self._submit(res.intent, now_ms)

    def _packet(self, s: str, schema: JevSchema) -> str:
        pos = self.portfolio.positions.get(s)
        return json.dumps({"symbol": s, "thesis": schema.thesis, "invalidation": schema.invalidation,
                           "position_qty": pos.qty if pos else 0, "avg_price": pos.avg_price if pos else 0,
                           "recent_states_oldest_first": self.recent_states.get(s, [])})

    # ---- execution ------------------------------------------------------
    def _submit(self, intent: OrderIntent, now_ms: int) -> None:
        s = intent.symbol
        marks = self.marks()
        snap = self.engines[s].snapshot(self.books[s], now_ms, self.portfolio, marks, self.context.get(s))
        v = self.risk.check(intent, self.portfolio, snap, marks, now_ms)  # BEFORE EVERY ORDER
        self.journal.write("risk", now_ms, decision_id=intent.decision_id, approved=v.approved,
                           qty_req=intent.qty, qty_ok=v.qty, reasons=v.reasons)
        if not v.approved:
            return
        fill = self.broker.execute(intent, v.qty, self.books[s], self.portfolio, now_ms)
        if fill:
            self.journal.write("fill", now_ms, fill=fill, reduce_only=intent.reduce_only, reason=intent.reason,
                               equity=self.portfolio.equity(self.marks()))

    def _check_brackets(self, s: str, now_ms: int) -> None:
        pos = self.portfolio.positions.get(s)
        if not pos or pos.qty == 0:
            return
        mid = self.marks()[s]
        schema = self.schemas[s]
        long = pos.qty > 0
        why = None
        if pos.stop_price and ((long and mid <= pos.stop_price) or (not long and mid >= pos.stop_price)):
            why = "stop"
        elif pos.take_price and ((long and mid >= pos.take_price) or (not long and mid <= pos.take_price)):
            why = "take"
        elif pos.opened_ms and now_ms - pos.opened_ms >= schema.max_hold_minutes * 60_000:
            why = "time"
        if why:
            self._submit(OrderIntent(s, "sell" if long else "buy", abs(pos.qty), True, f"bracket {why}",
                                     pos.entry_decision_id or "bracket"), now_ms)

    def _flatten_all(self, now_ms: int, why: str) -> None:
        for s, pos in list(self.portfolio.positions.items()):
            if pos.qty and s in self.books:
                self._submit(OrderIntent(s, "sell" if pos.qty > 0 else "buy", abs(pos.qty), True, why, "flatten"), now_ms)


# ---- event dispatch (shared by replay and live feeds) ---------------------
def handle_event(agent: Agent, e: dict) -> None:
    if e["type"] == "trade":
        agent.on_trade(e["symbol"], Trade(e["ts"], e["px"], e["sz"], e["side"]))
    elif e["type"] == "book":
        book = OrderBook(e["symbol"], e["ts"], tuple(BookLevel(*l) for l in e["bids"]),
                         tuple(BookLevel(*l) for l in e["asks"]))
        agent.on_book(book, e["ts"])
    elif e["type"] == "context":
        agent.on_context(e["symbol"], e["name"], ContextField(e["value"], e["ts"]))


def replay(agent: Agent, events: Iterable[dict]) -> None:
    for e in events:
        handle_event(agent, e)


def build_agent(cfg: Config, schema_paths: list[str], jev: JevClient, journal_path: str,
                root: str = ".", escalator=None, equity: float = 10_000.0) -> Agent:
    schemas = {sc.symbol: sc for sc in (load_schema(p) for p in schema_paths)}
    return Agent(cfg=cfg, schemas=schemas, jev=jev, risk=RiskManager(cfg.risk, root),
                 broker=PaperBroker(cfg.costs), journal=Journal(journal_path),
                 escalation=EscalationGate(cfg.escalation, escalator),
                 portfolio=Portfolio(cash=equity, peak_equity=equity, day_start_equity=equity))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", required=True, help="JSONL event file")
    ap.add_argument("--schema", action="append", required=True)
    ap.add_argument("--journal", default="data/journal.jsonl")
    ap.add_argument("--jev", choices=["mock", "http"], default="mock")
    ap.add_argument("--opus", action="store_true", help="enable Opus escalation (needs Anthropic credentials)")
    a = ap.parse_args()
    cfg = load_config()
    from .jev_client import HttpJevClient
    jev = MockJevClient() if a.jev == "mock" else HttpJevClient()
    esc = None
    if a.opus:
        from .escalation import OpusEscalator
        esc = OpusEscalator(cfg.escalation)
    agent = build_agent(cfg, a.schema, jev, a.journal, escalator=esc)
    with open(a.replay) as f:
        replay(agent, (json.loads(l) for l in f if l.strip()))
    m = agent.marks()
    print(json.dumps({"equity": round(agent.portfolio.equity(m), 2), "killed": agent.risk.killed()[0]}))


if __name__ == "__main__":
    main()
