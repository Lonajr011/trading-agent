"""Jev client: the REFLEX layer.

Wire format verified against docs.typesafe.ai (fetched 2026-11-28):
  POST https://api.typesafe.ai/v1/systemone
  Authorization: Bearer $TYPESAFE_API_KEY
  {"model": "jev-latest", "state": <str|object>,
   "questions": {<id>: {"type": "choice"|"score"|"noul", "instructions": ..., "criteria": ...}}}
  -> {"model": ..., "answers": {<id>: {"type": "choice", "choice", "probabilities", "confidence"}
                                     | {"type": "score", "score", "probabilities": {"0": p, ...}, "confidence"}
                                     | {"type": "noul", "noul": p_yes}}, "usage": {...}}
All questions in one request are evaluated in parallel.

Failure semantics: any error, timeout, or off-schema answer raises JevUnavailable.
The loop treats that as HOLD (fail closed). There is no retry inside a candle.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Protocol

from .jev_schema import Answer, JevDecision, JevSchema

DEFAULT_ENDPOINT = "https://api.typesafe.ai/v1/systemone"
DEFAULT_MODEL = "jev-latest"  # pin to a version (e.g. "jev-1.14.0") before going live


class JevUnavailable(RuntimeError):
    pass


class JevClient(Protocol):
    def decide(self, state: str, schema: JevSchema) -> JevDecision: ...


def build_request(state: str, schema: JevSchema, model: str = DEFAULT_MODEL) -> dict:
    questions = {}
    for q in schema.questions:
        item: dict = {"type": q.kind, "instructions": q.prompt}
        if q.kind == "choice":
            item["criteria"] = dict(zip(q.options, q.descriptions))
        elif q.kind == "score":
            item["criteria"] = list(q.descriptions)
        elif q.kind == "noul" and len(q.descriptions) == 2:
            item["criteria"] = {"true": q.descriptions[0], "false": q.descriptions[1]}
        questions[q.name] = item
    return {
        "model": model,
        "state": {"thesis": schema.thesis, "invalidation": schema.invalidation,
                  "legend": schema.instructions(), "market": json.loads(state)},
        "questions": questions,
    }


def parse_response(body: dict) -> dict[str, Answer]:
    out: dict[str, Answer] = {}
    for name, a in body["answers"].items():
        kind = a["type"]
        if kind == "choice":
            out[name] = Answer(a["choice"], float(a["probabilities"][a["choice"]]))
        elif kind == "score":
            probs = {int(k): float(v) for k, v in a["probabilities"].items()}
            level = max(probs, key=probs.get)  # most likely level, not the expected value
            out[name] = Answer(level, probs[level])
        elif kind == "noul":
            p_yes = float(a["noul"])
            out[name] = Answer(p_yes >= 0.5, p_yes if p_yes >= 0.5 else 1 - p_yes)
        else:
            raise ValueError(f"unexpected answer type {kind}")
    return out


class HttpJevClient:
    def __init__(self, endpoint: str | None = None, api_key: str | None = None,
                 model: str | None = None, timeout_s: float = 0.5):
        self.endpoint = endpoint or os.environ.get("JEV_ENDPOINT", DEFAULT_ENDPOINT)
        self.api_key = api_key or os.environ.get("TYPESAFE_API_KEY") or os.environ.get("JEV_API_KEY", "")
        self.model = model or os.environ.get("JEV_MODEL", DEFAULT_MODEL)
        self.timeout_s = timeout_s
        if not self.api_key:
            raise JevUnavailable("TYPESAFE_API_KEY not set (key from console.typesafe.ai/keys)")

    def decide(self, state: str, schema: JevSchema) -> JevDecision:
        t0 = time.perf_counter()
        req = urllib.request.Request(
            self.endpoint, data=json.dumps(build_request(state, schema, self.model)).encode(),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                ans = parse_response(json.loads(r.read()))
            d = JevDecision(regime=ans["regime"], direction=ans["direction"],
                            toxic_flow=ans["toxic_flow"], setup_quality=ans["setup_quality"],
                            risk_state=ans["risk_state"],
                            latency_ms=(time.perf_counter() - t0) * 1000)
            d.validate(schema)
            return d
        except Exception as e:  # network, 4xx/5xx, schema, KeyError, ValueError: all fail closed
            raise JevUnavailable(f"jev call failed: {type(e).__name__}: {e}") from e


class MockJevClient:
    """Deterministic stand-in for tests and replay. It is NOT a strategy and has no edge;
    it maps simple state features to answers so the plumbing can be exercised end to end."""

    def __init__(self, fixed: JevDecision | None = None):
        self.fixed = fixed
        self.calls = 0

    def decide(self, state: str, schema: JevSchema) -> JevDecision:
        self.calls += 1
        if self.fixed:
            self.fixed.validate(schema)
            return self.fixed
        s = json.loads(state)
        r15, flow, rv, dd = s["r15"], s["flow"], s["rv15"], s["dd"]
        regime = "crisis" if rv > 150 else "high_vol" if rv > 60 else "trending" if abs(r15) > 40 else "mean_reverting"
        if r15 > 20 and flow > 0.2:
            direction, p = "long", min(0.95, 0.6 + abs(flow) * 0.5)
        elif r15 < -20 and flow < -0.2:
            direction, p = "short", min(0.95, 0.6 + abs(flow) * 0.5)
        else:
            direction, p = "neutral", 0.7
        quality = 3 if p > 0.88 else 2 if p > 0.8 else 1 if p > 0.65 else 0
        risk = "reduce" if dd > 0.10 else "near_limit" if dd > 0.06 else "safe"
        return JevDecision(
            regime=Answer(regime, 0.8), direction=Answer(direction, p),
            toxic_flow=Answer(abs(s["imb"]) > 0.8, 0.75), setup_quality=Answer(quality, 0.7),
            risk_state=Answer(risk, 0.85), latency_ms=0.1)
