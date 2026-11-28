import json
from datetime import datetime, timezone

import pytest

from agent.config import PolicyConfig, RiskLimits
from agent.risk import RiskManager
from agent.state_engine import StateEngine
from agent.types import OrderIntent, Position

from conftest import T0, book, portfolio, trades


def snap(p, b=None, as_of=T0):
    e = StateEngine("BTC")
    for t in trades():
        e.on_trade(t)
    return e.snapshot(b or book(), as_of, p, {"BTC": 60000})


def buy(qty, reduce_only=False):
    return OrderIntent("BTC", "buy", qty, reduce_only, "t", "d")


def test_huge_model_size_is_clipped(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    v = rm.check(buy(1000.0), p, snap(p), {"BTC": 60000}, T0)
    assert v.approved
    assert v.qty * 60000 <= cfg.risk.max_order_notional_frac * 10_000 + 1e-6


def test_kill_file_blocks_new_risk_but_allows_reduce(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    (root / cfg.risk.kill_switch_file).touch()
    assert not rm.check(buy(0.01), p, snap(p), {"BTC": 60000}, T0).approved
    p.positions["BTC"] = Position(qty=-0.01, avg_price=60000)
    p.cash += 600
    assert rm.check(buy(0.01, reduce_only=True), p, snap(p), {"BTC": 60000}, T0).approved


def test_drawdown_latches_and_survives_restart(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    p.peak_equity = 10_000
    p.cash = 8_400  # 16% drawdown
    rm.monitor(p, p.equity({}), T0)
    assert rm.killed()[0] and rm.flatten_requested
    rm2 = RiskManager(cfg.risk, root)  # "restart"
    assert rm2.killed()[0]
    assert not rm2.check(buy(0.001), p, snap(p), {"BTC": 60000}, T0).approved


def test_operator_reset_requires_matching_token(cfg, root):
    rm = RiskManager(cfg.risk, root)
    rm.trip("test", 123)
    with pytest.raises(PermissionError):
        rm.operator_reset("999")
    rm.operator_reset("123")
    assert not rm.killed()[0]


def test_daily_loss_blocks_new_risk(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    p.cash = 9_650  # -3.5% today, 3.5% dd (< 15%)
    v = rm.check(buy(0.001), p, snap(p), {"BTC": 60000}, T0)
    assert not v.approved and "daily loss" in v.reasons[0]


def test_stale_and_wide_books_block_entries(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    assert not rm.check(buy(0.001), p, snap(p, book(ts=T0 - 5000)), {"BTC": 60000}, T0).approved
    assert not rm.check(buy(0.001), p, snap(p, book(spread_bps=60)), {"BTC": 60000}, T0).approved


def test_flip_refused(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    p.positions["BTC"] = Position(qty=-0.01, avg_price=60000)
    assert not rm.check(buy(0.02), p, snap(p), {"BTC": 60000}, T0).approved


def test_reduce_only_cannot_add(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    assert not rm.check(buy(0.01, reduce_only=True), p, snap(p), {"BTC": 60000}, T0).approved


def test_rate_limit(cfg, root):
    rm, p = RiskManager(cfg.risk, root), portfolio()
    ok = [rm.check(buy(0.0001), p, snap(p), {"BTC": 60000}, T0).approved for _ in range(10)]
    assert sum(ok) == cfg.risk.max_orders_per_minute


def test_event_blackout(cfg, root):
    fomc = int(datetime(2026, 12, 9, 18, tzinfo=timezone.utc).timestamp() * 1000)
    rm, p = RiskManager(cfg.risk, root), portfolio()
    p.day_utc = fomc // 86_400_000
    s = snap(p, book(ts=fomc), as_of=fomc)
    v = rm.check(buy(0.001), p, s, {"BTC": 60000}, fomc)
    assert not v.approved and "blackout" in v.reasons[0]


def test_config_refuses_looser_limits():
    base = dict(max_drawdown_frac=0.15, max_daily_loss_frac=0.03, max_position_frac=0.2, max_gross_leverage=1,
                max_order_notional_frac=0.1, max_orders_per_minute=6, max_book_age_ms=2000, max_spread_bps=25,
                kill_switch_file="k", latch_file="l")
    with pytest.raises(ValueError):
        RiskLimits(**{**base, "max_drawdown_frac": 0.30})
    with pytest.raises(ValueError):
        PolicyConfig(2, 0.80, 0.60, 0.5, kelly_cap=0.5, kelly_fraction=0.25, calibration_shrink=0.5)
    with pytest.raises(ValueError):
        PolicyConfig(1, 0.80, 0.60, 0.5, kelly_cap=0.25, kelly_fraction=0.25, calibration_shrink=0.5)
