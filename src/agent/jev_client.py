"""Jev client: the REFLEX layer.

IMPORTANT: The exact Jev HTTP request/response shape could not be verified from this build
environment (console.typesafe.ai and its docs were unreachable). `HttpJevClient._build_request`
and `_parse_response` are the ONLY two functions that encode the wire format; verify them
against the official docs before Phase 6 (Ship). Everything else depends on the
`JevClient` protocol, so swapping the wire format touches nothing outside this file.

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


class JevUnavailable(RuntimeError):
    pass


class JevClient(Protocol):
    def decide(self, state: str, schema: JevSchema) -> JevDecision: ...


class HttpJevClient:
    def __init__(self, endpoint: str | None = None, api_key: str | None = None,
                 timeout_s: float = 0.5):
        self.endpoint = endpoint or os.environ.get("JEV_ENDPOINT", "")
        self.api_key = api_key or os.environ.get("JEV_API_KEY", "")
        self.timeout_s = timeout_s
        if not self.endpoint or not self.api_key:
            raise JevUnavailable("JEV_ENDPOINT and JEV_API_KEY must be set (key from console.typesafe.ai)")

    # --- wire format: VERIFY AGAINST OFFICIAL DOCS -------------------------
    def _build_request(self, state: str, schema: JevSchema) -> dict:
        qs = []
        for q in schema.questions:
            item = {"name": q.name, "question": q.prompt, "type": q.kind}
            if q.kind == "choice":
                item["options"] = list(q.options)
            if q.kind == "score":
                item["min"], item["max"] = q.lo, q.hi
            qs.append(item)
        return {"model": "jev", "context": schema.instructions(), "state": state, "questions": qs}

    def _parse_response(self, body: dict) -> dict[str, Answer]:
        out = {}
        for a in body["answers"]:
            out[a["name"]] = Answer(value=a["value"], prob=float(a["probability"]))
        return out
    # ----------------------------------------------------------------------

    def decide(self, state: str, schema: JevSchema) -> JevDecision:
        t0 = time.perf_counter()
        req = urllib.request.Request(
            self.endpoint, data=json.dumps(self._build_request(state, schema)).encode(),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                ans = self._parse_response(json.loads(r.read()))
            d = JevDecision(regime=ans["regime"], direction=ans["direction"],
                            toxic_flow=ans["toxic_flow"], setup_quality=ans["setup_quality"],
                            risk_state=ans["risk_state"],
                            latency_ms=(time.perf_counter() - t0) * 1000)
            d.validate(schema)
            return d
        except JevUnavailable:
            raise
        except Exception as e:  # network, schema, KeyError, ValueError: all fail closed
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
