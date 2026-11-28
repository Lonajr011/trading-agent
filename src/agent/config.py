"""Typed config loader. Limits are read once at start and frozen."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RiskLimits:
    max_drawdown_frac: float
    max_daily_loss_frac: float
    max_position_frac: float
    max_gross_leverage: float
    max_order_notional_frac: float
    max_orders_per_minute: int
    max_book_age_ms: int
    max_spread_bps: float
    kill_switch_file: str
    latch_file: str

    def __post_init__(self) -> None:
        # Refuse to start with limits looser than the mandate.
        if not 0 < self.max_drawdown_frac <= 0.15:
            raise ValueError("max_drawdown_frac must be in (0, 0.15]")
        if not 0 < self.max_daily_loss_frac < self.max_drawdown_frac:
            raise ValueError("max_daily_loss_frac must be positive and below max_drawdown_frac")
        if self.max_gross_leverage > 3:
            raise ValueError("max_gross_leverage above 3 refused")


@dataclass(frozen=True)
class PolicyConfig:
    min_setup_quality: int
    min_direction_conf: float
    escalate_below_conf: float
    toxic_flow_block_prob: float
    kelly_cap: float
    kelly_fraction: float
    calibration_shrink: float

    def __post_init__(self) -> None:
        if self.kelly_cap > 0.25:
            raise ValueError("kelly_cap above quarter Kelly refused")
        if self.min_direction_conf < 0.80 or self.min_setup_quality < 2:
            raise ValueError("entry gate looser than mandate refused")


@dataclass(frozen=True)
class Costs:
    taker_fee_bps: float
    slippage_bps: float

    @property
    def round_trip_bps(self) -> float:
        return 2 * (self.taker_fee_bps + self.slippage_bps)


@dataclass(frozen=True)
class EscalationConfig:
    model: str
    max_per_hour: int
    cooldown_s: int


@dataclass(frozen=True)
class Config:
    risk: RiskLimits
    policy: PolicyConfig
    costs: Costs
    escalation: EscalationConfig
    candle_ms: int


def load_config(path: str | Path = "config/limits.toml") -> Config:
    raw = tomllib.loads(Path(path).read_text())
    return Config(
        risk=RiskLimits(**raw["risk"]),
        policy=PolicyConfig(**raw["policy"]),
        costs=Costs(**raw["costs"]),
        escalation=EscalationConfig(**raw["escalation"]),
        candle_ms=raw["loop"]["candle_ms"],
    )
