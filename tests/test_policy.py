from dataclasses import replace

import pytest

from agent import policy
from agent.state_engine import StateEngine
from agent.types import Action, Position

from conftest import T0, book, decision, portfolio, trades


def snap(p=None):
    e = StateEngine("BTC")
    for t in trades():
        e.on_trade(t)
    return e.snapshot(book(), T0, p or portfolio(), {"BTC": 60000})


def run(cfg, schema, jd, p=None):
    p = p or portfolio()
    return policy.decide(snap(p), jd, schema, p, 10_000, cfg.policy, cfg.costs, "d1")


@pytest.mark.parametrize("jd,why", [
    (decision(q=1), "setup_quality"),
    (decision(p=0.80), "direction conf"),
    (decision(risk="near_limit"), "risk_state"),
    (decision(direction="neutral", p=0.9), "neutral"),
    (decision(toxic=True), "toxic"),
])
def test_entry_gates(cfg, btc, jd, why):
    r = run(cfg, btc, jd)
    assert r.action == Action.HOLD and why in r.reason and r.intent is None


def test_enters_when_all_gates_pass(cfg, btc):
    r = run(cfg, btc, decision(p=0.9, q=2))
    assert r.action == Action.ENTER_LONG and r.intent.qty > 0
    assert r.intent.stop_price < 60000 < r.intent.take_price


def test_disallowed_direction_blocked_in_code(cfg, btc):
    eth_like = replace(btc, allowed_directions=("long",))
    r = run(cfg, eth_like, decision(direction="short", p=0.95, q=3))
    assert r.action == Action.HOLD and "not allowed" in r.reason


@pytest.mark.parametrize("jd", [decision(p=0.55), decision(regime="crisis", p=0.95)])
def test_escalation_triggers(cfg, btc, jd):
    r = run(cfg, btc, jd)
    assert r.escalate and r.intent is None


def test_kelly_capped_at_quarter(cfg, btc):
    r = run(cfg, btc, decision(p=0.99, q=3))
    assert r.kelly_used <= 0.25 * r.kelly_full + 1e-12


def test_kelly_negative_after_costs_means_no_trade(cfg, btc):
    tiny_tp = replace(btc, take_profit_bps=10, stop_loss_bps=60)
    r = run(cfg, tiny_tp, decision(p=0.95, q=3))
    assert r.action == Action.HOLD and "no edge" in r.reason


def test_reduce_always_allowed(cfg, btc):
    p = portfolio()
    p.positions["BTC"] = Position(qty=0.02, avg_price=60000)
    r = run(cfg, btc, decision(p=0.3, risk="reduce"), p)
    assert r.action == Action.REDUCE and r.intent.reduce_only


def test_uncalibrated_probability_is_shrunk(cfg, btc):
    assert policy.calibrate(0.9, btc, cfg.policy) == pytest.approx(0.7)
