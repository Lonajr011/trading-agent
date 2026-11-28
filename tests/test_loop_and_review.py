import json
import sys
from pathlib import Path

import pytest

from agent.escalation import EscalationGate, EscalationVerdict
from agent.jev_client import JevUnavailable, MockJevClient
from agent.jev_schema import JevSchema
from agent.loop import build_agent, replay
from agent import review

from conftest import ROOT, decision

sys.path.insert(0, str(ROOT / "scripts"))
import make_synthetic  # noqa: E402


@pytest.fixture
def tape(tmp_path):
    p = tmp_path / "tape.jsonl"
    make_synthetic.main(str(p), minutes=300, seed=3)
    return p


def events(p):
    return (json.loads(l) for l in open(p))


def test_end_to_end_paper_replay(cfg, root, tape):
    j = root / "journal.jsonl"
    a = build_agent(cfg, [str(ROOT / "schemas/BTC.json")], MockJevClient(), str(j), root=str(root))
    replay(a, events(tape))
    rows = [json.loads(l) for l in open(j)]
    kinds = {r["kind"] for r in rows}
    assert {"mark", "decision", "risk"} <= kinds
    # every fill was preceded by an approved risk check for the same decision
    approved = {r["decision_id"] for r in rows if r["kind"] == "risk" and r["approved"]}
    for f in (r for r in rows if r["kind"] == "fill"):
        assert f["fill"]["decision_id"] in approved
    assert a.portfolio.equity(a.marks()) > 0


def test_jev_outage_holds(cfg, root, tape):
    class Down:
        def decide(self, *_):
            raise JevUnavailable("down")
    j = root / "j.jsonl"
    a = build_agent(cfg, [str(ROOT / "schemas/BTC.json")], Down(), str(j), root=str(root))
    replay(a, events(tape))
    assert not any(json.loads(l)["kind"] == "fill" for l in open(j))


def test_crash_trips_kill_switch_and_flattens(cfg, root, tmp_path):
    p = tmp_path / "crash.jsonl"
    make_synthetic.main(str(p), minutes=200, seed=1, crash_at=60)
    j = root / "j.jsonl"
    # A reckless reflex: always long, max confidence. The risk layer must still hold the line.
    a = build_agent(cfg, [str(ROOT / "schemas/BTC.json")], MockJevClient(decision(p=0.99, q=3)), str(j),
                    root=str(root))
    replay(a, events(p))
    eq = a.portfolio.equity(a.marks())
    rows = [json.loads(l) for l in open(j)]
    assert any(r["kind"] == "fill" and r["reason"] == "bracket stop" for r in rows)  # code-side stops fired
    assert eq > 10_000 * (1 - cfg.risk.max_drawdown_frac)  # loss bounded well inside the hard limit


def test_escalation_can_only_derisk_and_fails_closed(cfg):
    class Boom:
        def review(self, *_):
            raise RuntimeError("api down")
    g = EscalationGate(cfg.escalation, Boom())
    v = g.maybe_review("BTC", "{}", now_s=1000)
    assert v.action == "hold" and g.is_blocked("BTC", 1001)
    with pytest.raises(Exception):
        EscalationVerdict(action="buy_more", reduce_fraction=0, invalidation_hit=False, rationale="")


def test_no_escalator_blocks_for_cooldown_only(cfg):
    g = EscalationGate(cfg.escalation, None)
    g.maybe_review("BTC", "{}", now_s=0)
    assert g.is_blocked("BTC", 1) and not g.is_blocked("BTC", cfg.escalation.cooldown_s + 1)


def test_brier_and_platt():
    assert review.brier([1, 0], [1, 0]) == 0
    assert review.brier([0.5, 0.5], [1, 0]) == 0.25
    # overconfident predictor: p=0.9 but only 60% hit => Platt should pull it down
    ps, ys = [0.9] * 100, [1] * 60 + [0] * 40
    a, b = review.fit_platt(ps, ys, iters=3000, lr=0.5)
    assert review.apply_platt(0.9, a, b) == pytest.approx(0.6, abs=0.03)


def test_review_writes_proposal_and_promote_is_gated(cfg, root, tape, tmp_path):
    j = root / "journal.jsonl"
    a = build_agent(cfg, [str(ROOT / "schemas/BTC.json")], MockJevClient(), str(j), root=str(root))
    replay(a, events(tape))
    sp = tmp_path / "BTC.json"
    sp.write_text((ROOT / "schemas/BTC.json").read_text())
    res = review.run_review(str(j), str(sp), str(tmp_path / "prop"), str(tmp_path / "rep"))
    assert res["n_labeled"] > 0 and Path(res["proposal"]).exists()
    cand = JevSchema.from_json(Path(res["proposal"]).read_text())
    assert cand.version == 2
    # promotion refuses risk-field edits
    bad = tmp_path / "bad.json"
    from dataclasses import replace
    bad.write_text(replace(cand, position_frac_cap=0.9).to_json())
    with pytest.raises(SystemExit):
        review.promote(str(bad), str(sp), str(j), approve=True)


def test_jev_wire_format_matches_docs(btc):
    from agent.jev_client import build_request, parse_response
    req = build_request('{"r15": 1.0}', btc)
    q = req["questions"]
    assert req["model"] == "jev-latest" and req["state"]["market"] == {"r15": 1.0}
    assert q["regime"]["type"] == "choice" and set(q["regime"]["criteria"]) == {"trending", "mean_reverting", "high_vol", "crisis"}
    assert q["setup_quality"]["type"] == "score" and len(q["setup_quality"]["criteria"]) == 4
    assert q["toxic_flow"]["type"] == "noul" and set(q["toxic_flow"]["criteria"]) == {"true", "false"}
    # response shaped exactly like the documented examples
    body = {"model": "jev-1.14.0", "answers": {
        "regime": {"type": "choice", "choice": "trending", "confidence": 0.7,
                   "probabilities": {"trending": 0.8, "mean_reverting": 0.1, "high_vol": 0.1, "crisis": 0.0}},
        "direction": {"type": "choice", "choice": "long", "confidence": 0.9,
                      "probabilities": {"long": 0.86, "short": 0.04, "neutral": 0.10}},
        "toxic_flow": {"type": "noul", "noul": 0.12},
        "setup_quality": {"type": "score", "score": 2.1, "confidence": 0.5,
                          "probabilities": {"0": 0.0, "1": 0.15, "2": 0.6, "3": 0.25}},
        "risk_state": {"type": "choice", "choice": "safe", "confidence": 0.9,
                       "probabilities": {"safe": 0.9, "near_limit": 0.08, "reduce": 0.02}}},
        "usage": {"input_tokens": 400, "output_tokens": 50}}
    a = parse_response(body)
    assert a["direction"].value == "long" and a["direction"].prob == 0.86
    assert a["toxic_flow"].value is False and abs(a["toxic_flow"].prob - 0.88) < 1e-9
    assert a["setup_quality"].value == 2 and a["setup_quality"].prob == 0.6


def test_live_feed_message_conversion():
    from agent.live_feed import book_event, trade_events
    tr = {"channel": "trades", "data": [
        {"coin": "BTC", "side": "A", "px": "59685.0", "sz": "0.002", "time": 2, "tid": 5},
        {"coin": "BTC", "side": "B", "px": "59686.0", "sz": "0.001", "time": 1, "tid": 9}]}
    ev = trade_events(tr)
    assert [e["side"] for e in ev] == ["buy", "sell"] and ev[0]["ts"] == 1  # sorted by time
    bk = {"channel": "l2Book", "data": {"coin": "BTC", "time": 7, "levels": [
        [{"px": "100.0", "sz": "1.5", "n": 2}], [{"px": "101.0", "sz": "2.0", "n": 1}]]}}
    b = book_event(bk)
    assert b["bids"] == [[100.0, 1.5]] and b["asks"] == [[101.0, 2.0]] and b["ts"] == 7
