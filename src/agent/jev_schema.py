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
    """Maps 1:1 to a TypeSafe System One question.
    kind: "choice" (options + one description each), "score" (ordered level descriptions,
    low to high; level number = index) or "noul" (yes/no; optional true/false descriptions)."""
    name: str
    kind: Literal["choice", "score", "noul"]
    prompt: str
    options: tuple[str, ...] = ()
    descriptions: tuple[str, ...] = ()  # choice: one per option; score: one per level; noul: (true, false)


BASE_QUESTIONS: tuple[Question, ...] = (
    Question("regime", "choice",
             "Which regime best describes `market` (microstructure and recent returns)?", REGIMES,
             ("Sustained directional move: r15 and flow agree, volatility moderate",
              "Choppy, range-bound: returns reverse, flow alternates, volatility low",
              "Large swings in both directions: rv15 elevated, spread widening",
              "Disorderly selling or buying: extreme rv15, one-sided flow, liquidity vanishing")),
    Question("direction", "choice",
             "Over the next 1-4 hours, which side has the better risk-adjusted expectancy, given "
             "`thesis` and `invalidation`?", DIRECTIONS,
             ("Price more likely to rise enough to justify a long",
              "Price more likely to fall enough to justify a short",
              "No side has a clear edge; stay flat")),
    Question("toxic_flow", "noul",
             "Is order flow in `market` likely informed/toxic, so a new entry would be adversely selected?",
             descriptions=("One-sided aggression, book pulling or spread widening against the entry side",
                           "Balanced two-way flow with a stable book")),
    Question("setup_quality", "score",
             "How cleanly does `market` match the setup described in `thesis`?",
             descriptions=("No match", "Weak or partial match", "Clear match", "Textbook match")),
    Question("risk_state", "choice",
             "Given inventory (inv), drawdown (dd) and daily PnL (dpl) in `market`, what should exposure do?",
             RISK_STATES,
             ("Exposure can stay or grow within limits",
              "Exposure is close to where it should stop growing",
              "Exposure should be reduced now")),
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
        d["questions"] = tuple(Question(**{**q, "options": tuple(q["options"]),
                                           "descriptions": tuple(q.get("descriptions", ()))})
                               for q in d["questions"])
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
