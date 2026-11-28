"""Typed Jev decision schema.

One schema per finalist. All five questions are asked in ONE call and answered in parallel.
The schema carries judgment questions only: no thresholds, no sizes, no side effects.
Those live in policy.py / risk.py / config/limits.toml.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

REGIMES = ("trending", "mean_reverting", "high_vol", "crisis")
DIRECTIONS = ("long", "short", "neutral")
RISK_STATES = ("safe", "near_limit", "reduce")


@dataclass(frozen=True)
class Question:
    name: str
    kind: Literal["choice", "bool", "score"]
    prompt: str
    options: tuple[str, ...] = ()
    lo: int = 0
    hi: int = 0


BASE_QUESTIONS: tuple[Question, ...] = (
    Question("regime", "choice",
             "Which regime best describes the current microstructure and recent returns?", REGIMES),
    Question("direction", "choice",
             "Over the next 1-4 hours, which side has the better risk-adjusted expectancy, "
             "given the thesis and its invalidation conditions?", DIRECTIONS),
    Question("toxic_flow", "bool",
             "Is current order flow likely informed/toxic (one-sided aggression, book pulling, "
             "spread widening) such that a passive or new entry would be adversely selected?"),
    Question("setup_quality", "score",
             "Rate how cleanly the current state matches the thesis setup: 0 none, 1 weak, "
             "2 clear, 3 textbook.", lo=0, hi=3),
    Question("risk_state", "choice",
             "Given inventory, drawdown and daily PnL in the state, should exposure stay, "
             "be near its limit, or be reduced?", RISK_STATES),
)


@dataclass(frozen=True)
class JevSchema:
    version: int
    symbol: str
    thesis: str  # short, stable context given to Jev alongside the numeric state
    invalidation: str
    allowed_directions: tuple[str, ...]  # enforced in CODE, not by asking Jev nicely
    take_profit_bps: float
    stop_loss_bps: float
    max_hold_minutes: int
    position_frac_cap: float  # per-asset cap, tighter than the global hard limit
    context_fields: tuple[str, ...]
    questions: tuple[Question, ...] = BASE_QUESTIONS
    calibrator: dict = field(default_factory=dict)  # {"a":..,"b":..} Platt params, fitted nightly

    def instructions(self) -> str:
        return (f"Asset {self.symbol}. Thesis: {self.thesis} "
                f"Invalidation: {self.invalidation} "
                f"State keys: mid, spr=spread bps, imb=top5 imbalance, mpd=microprice dev bps, "
                f"r1/r15=returns bps, rv15=1m vol bps, flow=signed 5m aggression, inv=inventory/equity, "
                f"upl=unrealized bps, dd=drawdown, dpl=daily pnl, ctx=research context.")

    def to_json(self) -> str:
        d = asdict(self)
        return json.dumps(d, indent=2, sort_keys=True)

    @staticmethod
    def from_json(text: str) -> "JevSchema":
        d = json.loads(text)
        d["questions"] = tuple(Question(**{**q, "options": tuple(q["options"])}) for q in d["questions"])
        for k in ("allowed_directions", "context_fields"):
            d[k] = tuple(d[k])
        return JevSchema(**d)


def load_schema(path: str | Path) -> JevSchema:
    return JevSchema.from_json(Path(path).read_text())


@dataclass(frozen=True)
class Answer:
    value: str | bool | int
    prob: float  # calibrated probability Jev assigns to `value`


@dataclass(frozen=True)
class JevDecision:
    regime: Answer
    direction: Answer
    toxic_flow: Answer  # value=bool, prob = P(value)
    setup_quality: Answer
    risk_state: Answer
    latency_ms: float = 0.0

    def p_toxic(self) -> float:
        return self.toxic_flow.prob if self.toxic_flow.value else 1 - self.toxic_flow.prob

    def validate(self, schema: JevSchema) -> None:
        """Typed output is the contract. Anything off-schema is rejected, never coerced."""
        if self.regime.value not in REGIMES:
            raise ValueError(f"bad regime {self.regime.value}")
        if self.direction.value not in DIRECTIONS:
            raise ValueError(f"bad direction {self.direction.value}")
        if not isinstance(self.toxic_flow.value, bool):
            raise ValueError("toxic_flow not bool")
        if not (isinstance(self.setup_quality.value, int) and 0 <= self.setup_quality.value <= 3):
            raise ValueError("setup_quality out of range")
        if self.risk_state.value not in RISK_STATES:
            raise ValueError(f"bad risk_state {self.risk_state.value}")
        for a in (self.regime, self.direction, self.toxic_flow, self.setup_quality, self.risk_state):
            if not 0.0 <= a.prob <= 1.0:
                raise ValueError("probability out of [0,1]")
