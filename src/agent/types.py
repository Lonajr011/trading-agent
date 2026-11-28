"""Core value types. Everything is frozen: state flows forward, never mutates in place."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


@dataclass(frozen=True)
class BookLevel:
    price: float
    size: float


@dataclass(frozen=True)
class OrderBook:
    symbol: str
    ts_ms: int  # exchange event time of this book state
    bids: tuple[BookLevel, ...]  # best first
    asks: tuple[BookLevel, ...]  # best first

    def best_bid(self) -> float:
        return self.bids[0].price

    def best_ask(self) -> float:
        return self.asks[0].price


@dataclass(frozen=True)
class Trade:
    ts_ms: int
    price: float
    size: float
    aggressor: str  # "buy" | "sell"


@dataclass(frozen=True)
class ContextField:
    """Slow-moving research input (funding, OI change, ...). Carries its own observation time
    so the state engine can refuse anything observed after the snapshot time."""
    value: float
    ts_ms: int


@dataclass
class Position:
    qty: float = 0.0  # signed base units
    avg_price: float = 0.0
    stop_price: float | None = None
    take_price: float | None = None
    opened_ms: int | None = None
    entry_decision_id: str | None = None


@dataclass
class Portfolio:
    cash: float
    positions: dict[str, Position] = field(default_factory=dict)
    peak_equity: float = 0.0
    day_start_equity: float = 0.0
    day_utc: int = -1  # days since epoch

    def position(self, symbol: str) -> Position:
        return self.positions.setdefault(symbol, Position())

    def equity(self, marks: dict[str, float]) -> float:
        return self.cash + sum(p.qty * marks.get(s, p.avg_price) for s, p in self.positions.items())

    def gross_notional(self, marks: dict[str, float]) -> float:
        return sum(abs(p.qty) * marks.get(s, p.avg_price) for s, p in self.positions.items())


class Action(str, Enum):
    HOLD = "hold"
    ENTER_LONG = "enter_long"
    ENTER_SHORT = "enter_short"
    REDUCE = "reduce"
    EXIT = "exit"


@dataclass(frozen=True)
class OrderIntent:
    symbol: str
    side: str  # "buy" | "sell"
    qty: float  # positive base units
    reduce_only: bool
    reason: str
    decision_id: str
    stop_price: float | None = None
    take_price: float | None = None


@dataclass(frozen=True)
class Fill:
    symbol: str
    side: str
    qty: float
    price: float  # average fill price incl. slippage
    fee: float
    ts_ms: int
    decision_id: str
