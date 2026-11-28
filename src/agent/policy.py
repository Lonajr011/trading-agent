"""Policy: turns a validated Jev decision into an order INTENT. It never places orders.

Every number here comes from config or code. Jev contributes labels + probabilities only.
The risk layer gets the final word on every intent this module emits.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .config import Costs, PolicyConfig
from .jev_schema import JevDecision, JevSchema
from .state_engine import Snapshot
from .types import Action, OrderIntent, Portfolio


@dataclass(frozen=True)
class PolicyResult:
    action: Action
    intent: OrderIntent | None
    escalate: bool
    reason: str
    p_raw: float = 0.0
    p_cal: float = 0.0
    kelly_full: float = 0.0
    kelly_used: float = 0.0


def calibrate(p: float, schema: JevSchema, cfg: PolicyConfig) -> float:
    """Map Jev's direction probability to P(take-profit before stop).
    These are DIFFERENT events: until the nightly review has fitted a Platt calibrator on our own
    outcomes, shrink hard toward 0.5 rather than trusting the raw number."""
    c = schema.calibrator
    if c and c.get("n", 0) >= 200:
        p = min(max(p, 1e-4), 1 - 1e-4)
        z = c["a"] * math.log(p / (1 - p)) + c["b"]
        return 1 / (1 + math.exp(-z))
    return 0.5 + cfg.calibration_shrink * (p - 0.5)


def kelly_fraction(p: float, tp_bps: float, sl_bps: float, costs: Costs) -> float:
    """Binary-outcome Kelly with payoff net of round-trip costs.
    Win = tp - costs, loss = sl + costs (both in bps of notional). Returns fraction of equity
    to put AT RISK (i.e. lost if the stop is hit). <= 0 means no bet."""
    win = tp_bps - costs.round_trip_bps
    loss = sl_bps + costs.round_trip_bps
    if win <= 0:
        return 0.0
    b = win / loss
    return p - (1 - p) / b


def decide(snap: Snapshot, jev: JevDecision, schema: JevSchema, portfolio: Portfolio,
           equity: float, cfg: PolicyConfig, costs: Costs, decision_id: str) -> PolicyResult:
    pos = portfolio.positions.get(snap.symbol)
    qty = pos.qty if pos else 0.0
    p_dir = jev.direction.prob

    # 1. De-risking is always allowed and never needs a confident model.
    if jev.risk_state.value == "reduce" and qty != 0:
        side = "sell" if qty > 0 else "buy"
        return PolicyResult(Action.REDUCE, OrderIntent(snap.symbol, side, abs(qty) / 2, True,
                            "jev risk_state=reduce", decision_id), False, "reduce half", p_dir)

    # 2. Escalation triggers: low confidence or crisis. No new risk on this candle.
    if jev.regime.value == "crisis" or p_dir < cfg.escalate_below_conf:
        why = "crisis regime" if jev.regime.value == "crisis" else f"direction conf {p_dir:.2f} < {cfg.escalate_below_conf}"
        return PolicyResult(Action.HOLD, None, True, f"escalate: {why}", p_dir)

    # 3. Already positioned: entries are one-shot; exits are handled by brackets in loop.py.
    if qty != 0:
        return PolicyResult(Action.HOLD, None, False, "in position; brackets manage exit", p_dir)

    # 4. Entry gate. All conditions in code.
    d = jev.direction.value
    gates = [
        (d != "neutral", "direction neutral"),
        (d in schema.allowed_directions, f"direction {d} not allowed for {schema.symbol}"),
        (jev.setup_quality.value >= cfg.min_setup_quality, f"setup_quality {jev.setup_quality.value} < {cfg.min_setup_quality}"),
        (p_dir > cfg.min_direction_conf, f"direction conf {p_dir:.2f} <= {cfg.min_direction_conf}"),
        (jev.risk_state.value == "safe", f"risk_state {jev.risk_state.value}"),
        (jev.p_toxic() < cfg.toxic_flow_block_prob, f"toxic flow p={jev.p_toxic():.2f}"),
    ]
    for ok, why in gates:
        if not ok:
            return PolicyResult(Action.HOLD, None, False, f"gate: {why}", p_dir)

    # 5. Size: fractional Kelly on the CALIBRATED probability, capped at quarter Kelly.
    p_cal = calibrate(p_dir, schema, cfg)
    f_full = kelly_fraction(p_cal, schema.take_profit_bps, schema.stop_loss_bps, costs)
    if f_full <= 0:
        return PolicyResult(Action.HOLD, None, False, f"no edge after costs (p_cal={p_cal:.3f})",
                            p_dir, p_cal, f_full)
    f_used = min(cfg.kelly_fraction, cfg.kelly_cap) * f_full
    risk_budget = f_used * equity  # $ lost if stop hit
    notional = risk_budget / ((schema.stop_loss_bps + costs.round_trip_bps) / 1e4)
    notional = min(notional, schema.position_frac_cap * equity)  # per-asset cap; risk.py caps again
    qty_new = notional / snap.mid
    if qty_new <= 0:
        return PolicyResult(Action.HOLD, None, False, "zero size", p_dir, p_cal, f_full, f_used)

    long = d == "long"
    stop = snap.mid * (1 - schema.stop_loss_bps / 1e4) if long else snap.mid * (1 + schema.stop_loss_bps / 1e4)
    take = snap.mid * (1 + schema.take_profit_bps / 1e4) if long else snap.mid * (1 - schema.take_profit_bps / 1e4)
    intent = OrderIntent(snap.symbol, "buy" if long else "sell", qty_new, False,
                         f"{d} q={jev.setup_quality.value} p={p_dir:.2f} pc={p_cal:.2f} k={f_used:.4f}",
                         decision_id, stop, take)
    return PolicyResult(Action.ENTER_LONG if long else Action.ENTER_SHORT, intent, False, "enter",
                        p_dir, p_cal, f_full, f_used)
