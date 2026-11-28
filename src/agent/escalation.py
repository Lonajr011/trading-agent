"""Escalation to the BRAIN (Claude Opus 5.5) when Jev confidence < 0.60 or regime == crisis.

The verdict can only DE-RISK: hold, reduce, flatten, or allow the reflex to resume.
It cannot open, size, or loosen a limit. Any failure (no key, refusal, timeout, bad JSON)
leaves the symbol in HOLD. Rate-limited so a choppy market cannot run up a bill.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from .config import EscalationConfig


class EscalationVerdict(BaseModel):
    action: Literal["hold", "reduce", "flatten", "resume_allowed"]
    reduce_fraction: float = Field(ge=0.0, le=1.0, description="fraction of position to cut if action=reduce")
    invalidation_hit: bool = Field(description="true if the thesis invalidation condition appears met")
    rationale: str = Field(max_length=1200)


SYSTEM = (
    "You are the risk reviewer for an automated crypto trading system. A fast model flagged low "
    "confidence or a crisis regime. You receive the thesis, its invalidation condition, the recent "
    "numeric state history, and the current position. Decide only whether to hold, reduce, flatten, "
    "or allow the fast model to resume normal gating. You cannot open or increase positions. "
    "Prefer survival over profit. If the evidence is ambiguous, choose hold."
)


class Escalator(Protocol):
    def review(self, symbol: str, packet: str) -> EscalationVerdict: ...


class OpusEscalator:
    def __init__(self, cfg: EscalationConfig):
        import anthropic  # optional dependency; imported lazily

        self.cfg = cfg
        self.client = anthropic.Anthropic()

    def review(self, symbol: str, packet: str) -> EscalationVerdict:
        resp = self.client.messages.parse(
            model=self.cfg.model,
            max_tokens=16000,
            output_config={"effort": "high"},
            system=SYSTEM,
            messages=[{"role": "user", "content": packet}],
            output_format=EscalationVerdict,
        )
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            # Deliberately no model fallback: a declined review fails closed to HOLD.
            return EscalationVerdict(action="hold", reduce_fraction=0.0, invalidation_hit=False,
                                     rationale=f"no verdict (stop_reason={resp.stop_reason})")
        return resp.parsed_output


@dataclass
class EscalationGate:
    """Rate limiting + per-symbol state. While a symbol is escalated, no new entries."""
    cfg: EscalationConfig
    escalator: Escalator | None
    _calls: list[float] = field(default_factory=list)
    _last: dict[str, float] = field(default_factory=dict)
    # symbol -> unix seconds until which new entries are blocked (inf = until Opus says resume)
    blocked_until: dict[str, float] = field(default_factory=dict)

    def is_blocked(self, symbol: str, now_s: float) -> bool:
        return self.blocked_until.get(symbol, 0.0) > now_s

    def maybe_review(self, symbol: str, packet: str, now_s: float | None = None) -> EscalationVerdict | None:
        now_s = now_s if now_s is not None else time.time()
        if self.escalator is None:
            # No brain configured: block entries for one cooldown, then let the gates decide again.
            self.blocked_until[symbol] = now_s + self.cfg.cooldown_s
            return None
        self.blocked_until[symbol] = float("inf")
        self._calls = [t for t in self._calls if t > now_s - 3600]
        if (len(self._calls) >= self.cfg.max_per_hour
                or now_s - self._last.get(symbol, -1e18) < self.cfg.cooldown_s):
            return None  # stays blocked; HOLD
        self._calls.append(now_s)
        self._last[symbol] = now_s
        try:
            v = self.escalator.review(symbol, packet)
        except Exception as e:  # network, auth, validation: fail closed
            return EscalationVerdict(action="hold", reduce_fraction=0.0, invalidation_hit=False,
                                     rationale=f"escalation error: {type(e).__name__}")
        if v.action == "resume_allowed" and not v.invalidation_hit:
            self.blocked_until.pop(symbol, None)
        return v
