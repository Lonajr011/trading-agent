"""Deterministic state engine.

Turns the live order book + trade tape + portfolio into ONE compact numeric snapshot.
That snapshot (rendered as text, < 400 tokens) is the only thing Jev ever sees.

Causality rules (enforced, tested):
  * Every input carries an event time. A snapshot at `as_of_ms` uses only inputs with ts <= as_of_ms.
  * A book newer than as_of_ms raises CausalityError (it would be a look-ahead).
  * Trades arriving out of order are rejected, not re-sorted, so replay == live.
  * Context fields (funding, OI, ...) observed after as_of_ms raise CausalityError.
All arithmetic happens here. The model never computes a price, a volatility, or a PnL.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
from collections import deque
from dataclasses import dataclass

from .types import ContextField, OrderBook, Portfolio, Trade

MAX_PROMPT_TOKENS = 400
# Conservative: numeric JSON tokenizes at roughly 2.5-3.5 chars/token. Use 2.5 so the
# estimate over-counts; the real count will be lower.
CHARS_PER_TOKEN_FLOOR = 2.5


class CausalityError(ValueError):
    pass


class SnapshotTooLarge(ValueError):
    pass


@dataclass(frozen=True)
class Snapshot:
    symbol: str
    as_of_ms: int
    book_ts_ms: int
    book_age_ms: int
    mid: float
    spread_bps: float
    imbalance_5: float  # (bid_sz - ask_sz) / (bid_sz + ask_sz), top 5 levels, in [-1, 1]
    microprice_dev_bps: float
    ret_1m_bps: float
    ret_15m_bps: float
    rv_15m_bps: float  # realized vol of 1-minute log returns over 15m, per-minute, bps
    flow_5m: float  # signed aggressor volume / total volume over 5m, in [-1, 1]
    trades_5m: int
    inventory_frac: float  # position notional / equity, signed
    unrealized_bps: float  # vs avg entry, signed by position
    drawdown_frac: float  # from equity peak, >= 0
    daily_pnl_frac: float
    context: tuple[tuple[str, float], ...]  # sorted (name, value)

    def to_prompt(self) -> str:
        """Compact, deterministic, key-sorted rendering. Raises if over budget."""
        d = {
            "sym": self.symbol,
            "t": self.as_of_ms,
            "age": self.book_age_ms,
            "mid": _sig(self.mid),
            "spr": round(self.spread_bps, 2),
            "imb": round(self.imbalance_5, 3),
            "mpd": round(self.microprice_dev_bps, 2),
            "r1": round(self.ret_1m_bps, 1),
            "r15": round(self.ret_15m_bps, 1),
            "rv15": round(self.rv_15m_bps, 1),
            "flow": round(self.flow_5m, 3),
            "n5": self.trades_5m,
            "inv": round(self.inventory_frac, 3),
            "upl": round(self.unrealized_bps, 1),
            "dd": round(self.drawdown_frac, 4),
            "dpl": round(self.daily_pnl_frac, 4),
            "ctx": {k: round(v, 5) for k, v in self.context},
        }
        text = json.dumps(d, separators=(",", ":"), sort_keys=True)
        est = math.ceil(len(text) / CHARS_PER_TOKEN_FLOOR)
        if est >= MAX_PROMPT_TOKENS:
            raise SnapshotTooLarge(f"snapshot ~{est} tokens >= {MAX_PROMPT_TOKENS}")
        return text

    def digest(self) -> str:
        return hashlib.sha256(self.to_prompt().encode()).hexdigest()[:16]


def _sig(x: float, digits: int = 7) -> float:
    if x == 0:
        return 0.0
    return round(x, digits - 1 - int(math.floor(math.log10(abs(x)))))


class StateEngine:
    def __init__(self, symbol: str, history_ms: int = 16 * 60_000):
        self.symbol = symbol
        self.history_ms = history_ms
        self._trades: deque[Trade] = deque()
        self._trade_ts: list[int] = []  # parallel to _trades for bisect; rebuilt on trim
        self._last_trade_ts = -1
        self.started_ms: int | None = None
        self.rejected_out_of_order = 0
        self.rejected_malformed = 0

    # ---- ingestion -------------------------------------------------------
    def on_trade(self, t: Trade) -> bool:
        if t.ts_ms < self._last_trade_ts:
            self.rejected_out_of_order += 1
            return False
        if t.price <= 0 or t.size <= 0 or t.aggressor not in ("buy", "sell"):
            self.rejected_malformed += 1  # bad tick from the feed: drop and count, never crash the loop
            return False
        self._last_trade_ts = t.ts_ms
        if self.started_ms is None:
            self.started_ms = t.ts_ms
        self._trades.append(t)
        self._trade_ts.append(t.ts_ms)
        cutoff = t.ts_ms - self.history_ms
        if self._trades and self._trades[0].ts_ms < cutoff:
            while self._trades and self._trades[0].ts_ms < cutoff:
                self._trades.popleft()
            self._trade_ts = [x.ts_ms for x in self._trades]
        return True

    def warmed_up(self, as_of_ms: int, need_ms: int = 15 * 60_000) -> bool:
        """True once the tape covers the longest lookback (15m returns / volatility)."""
        return self.started_ms is not None and as_of_ms - self.started_ms >= need_ms

    # ---- snapshot --------------------------------------------------------
    def snapshot(
        self,
        book: OrderBook,
        as_of_ms: int,
        portfolio: Portfolio,
        marks: dict[str, float],
        context: dict[str, ContextField] | None = None,
    ) -> Snapshot:
        if book.symbol != self.symbol:
            raise ValueError("book symbol mismatch")
        if book.ts_ms > as_of_ms:
            raise CausalityError(f"book ts {book.ts_ms} > as_of {as_of_ms}")
        if not book.bids or not book.asks:
            raise ValueError("empty book side")
        bb, ba = book.best_bid(), book.best_ask()
        if bb >= ba:
            raise ValueError(f"crossed book {bb} >= {ba}")

        mid = (bb + ba) / 2
        spread_bps = (ba - bb) / mid * 1e4
        bsz = sum(l.size for l in book.bids[:5])
        asz = sum(l.size for l in book.asks[:5])
        imb = (bsz - asz) / (bsz + asz) if bsz + asz > 0 else 0.0
        b1, a1 = book.bids[0].size, book.asks[0].size
        micro = (ba * b1 + bb * a1) / (b1 + a1) if b1 + a1 > 0 else mid
        mpd = (micro - mid) / mid * 1e4

        # Only trades at or before as_of. bisect_right => includes ts == as_of.
        hi = bisect.bisect_right(self._trade_ts, as_of_ms)
        trades = [self._trades[i] for i in range(hi)]

        def px_at(ts: int) -> float | None:
            j = bisect.bisect_right(self._trade_ts, ts, 0, hi) - 1
            return self._trades[j].price if j >= 0 else None

        last = px_at(as_of_ms)
        p1, p15 = px_at(as_of_ms - 60_000), px_at(as_of_ms - 900_000)
        r1 = _bps(last, p1)
        r15 = _bps(last, p15)

        # 1-minute log returns over the last 15 minutes, from last-trade-at-or-before marks.
        marks_1m = [px_at(as_of_ms - k * 60_000) for k in range(15, -1, -1)]
        rets = [math.log(b / a) for a, b in zip(marks_1m, marks_1m[1:]) if a and b]
        rv = _std(rets) * 1e4 if len(rets) >= 5 else 0.0

        w5 = as_of_ms - 300_000
        recent = [t for t in trades if t.ts_ms > w5]
        vb = sum(t.size for t in recent if t.aggressor == "buy")
        vs = sum(t.size for t in recent if t.aggressor == "sell")
        flow = (vb - vs) / (vb + vs) if vb + vs > 0 else 0.0

        equity = portfolio.equity(marks)
        pos = portfolio.positions.get(self.symbol)
        qty = pos.qty if pos else 0.0
        inv = qty * mid / equity if equity > 0 else 0.0
        upl = 0.0
        if pos and qty != 0 and pos.avg_price > 0:
            upl = (mid / pos.avg_price - 1) * 1e4 * (1 if qty > 0 else -1)
        peak = max(portfolio.peak_equity, equity)
        dd = (peak - equity) / peak if peak > 0 else 0.0
        dpl = (equity / portfolio.day_start_equity - 1) if portfolio.day_start_equity > 0 else 0.0

        ctx: list[tuple[str, float]] = []
        for k, f in sorted((context or {}).items()):
            if f.ts_ms > as_of_ms:
                raise CausalityError(f"context {k} observed at {f.ts_ms} > as_of {as_of_ms}")
            ctx.append((k, float(f.value)))

        return Snapshot(
            symbol=self.symbol, as_of_ms=as_of_ms, book_ts_ms=book.ts_ms,
            book_age_ms=as_of_ms - book.ts_ms, mid=mid, spread_bps=spread_bps,
            imbalance_5=imb, microprice_dev_bps=mpd, ret_1m_bps=r1, ret_15m_bps=r15,
            rv_15m_bps=rv, flow_5m=flow, trades_5m=len(recent), inventory_frac=inv,
            unrealized_bps=upl, drawdown_frac=dd, daily_pnl_frac=dpl, context=tuple(ctx),
        )


def _bps(a: float | None, b: float | None) -> float:
    return (a / b - 1) * 1e4 if a and b else 0.0


def _std(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
