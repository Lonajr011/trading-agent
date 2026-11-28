"""Execution. PaperBroker walks the visible book, adds slippage and taker fees, and updates the
portfolio. LiveBroker is intentionally unimplemented: wiring real keys is a Ship-phase gate."""
from __future__ import annotations

from typing import Protocol

from .config import Costs
from .types import Fill, OrderBook, OrderIntent, Portfolio


class Broker(Protocol):
    def execute(self, intent: OrderIntent, qty: float, book: OrderBook, p: Portfolio, now_ms: int) -> Fill | None: ...


class PaperBroker:
    def __init__(self, costs: Costs):
        self.costs = costs

    def execute(self, intent: OrderIntent, qty: float, book: OrderBook, p: Portfolio, now_ms: int) -> Fill | None:
        levels = book.asks if intent.side == "buy" else book.bids
        remaining, cost = qty, 0.0
        for lvl in levels:
            take = min(remaining, lvl.size)
            cost += take * lvl.price
            remaining -= take
            if remaining <= 1e-12:
                break
        if remaining > 1e-12:  # not enough visible depth: fill only what exists
            qty -= remaining
        if qty <= 0:
            return None
        vwap = cost / qty
        slip = self.costs.slippage_bps / 1e4
        px = vwap * (1 + slip) if intent.side == "buy" else vwap * (1 - slip)
        fee = qty * px * self.costs.taker_fee_bps / 1e4

        pos = p.position(intent.symbol)
        signed = qty if intent.side == "buy" else -qty
        new_qty = pos.qty + signed
        if pos.qty == 0 or pos.qty * signed > 0:  # open / add
            pos.avg_price = (pos.avg_price * abs(pos.qty) + px * qty) / abs(new_qty)
        elif pos.qty * new_qty < 0:  # flip (risk layer prevents this; handle anyway)
            pos.avg_price = px
        p.cash -= signed * px + fee
        pos.qty = 0.0 if abs(new_qty) < 1e-12 else new_qty
        if pos.qty == 0:
            pos.avg_price, pos.stop_price, pos.take_price, pos.opened_ms, pos.entry_decision_id = 0.0, None, None, None, None
        elif not intent.reduce_only:
            pos.stop_price, pos.take_price = intent.stop_price, intent.take_price
            pos.opened_ms, pos.entry_decision_id = now_ms, intent.decision_id
        return Fill(intent.symbol, intent.side, qty, px, fee, now_ms, intent.decision_id)


class LiveBroker:
    def __init__(self, *_, **__):
        raise NotImplementedError(
            "Live execution is gated. Implement against your venue's SDK only after paper + shadow "
            "results pass review, with withdrawal-disabled, IP-allowlisted, trade-only keys.")
