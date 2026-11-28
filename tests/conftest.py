import shutil
from pathlib import Path

import pytest

from agent.config import load_config
from agent.jev_schema import Answer, JevDecision, load_schema
from agent.types import BookLevel, OrderBook, Portfolio, Trade

ROOT = Path(__file__).resolve().parents[1]
T0 = 1_764_201_600_000  # 2025-11-27 00:00 UTC: outside every configured blackout


@pytest.fixture
def cfg():
    return load_config(ROOT / "config/limits.toml")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "state").mkdir()
    (tmp_path / "config").mkdir()
    shutil.copy(ROOT / "config/blackouts.toml", tmp_path / "config/blackouts.toml")
    return tmp_path


@pytest.fixture
def btc():
    return load_schema(ROOT / "schemas/BTC.json")


def book(mid=60000.0, ts=T0, spread_bps=2.0, sym="BTC", bid_sz=1.0, ask_sz=1.0):
    h = mid * spread_bps / 2e4
    return OrderBook(sym, ts, tuple(BookLevel(mid - h - i, bid_sz) for i in range(5)),
                     tuple(BookLevel(mid + h + i, ask_sz) for i in range(5)))


def portfolio(cash=10_000.0):
    return Portfolio(cash=cash, peak_equity=cash, day_start_equity=cash, day_utc=T0 // 86_400_000)


def decision(direction="long", p=0.9, q=2, regime="trending", risk="safe", toxic=False):
    return JevDecision(Answer(regime, 0.8), Answer(direction, p), Answer(toxic, 0.9),
                       Answer(q, 0.8), Answer(risk, 0.9))


def trades(n=400, start=T0 - 900_000, px=60000.0, step_ms=2500, drift=0.0):
    out = []
    for i in range(n):
        px *= 1 + drift
        out.append(Trade(start + i * step_ms, px, 0.1, "buy" if i % 3 else "sell"))
    return out
