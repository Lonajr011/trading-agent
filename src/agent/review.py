"""Overnight review. Reads ONLY the journal; never touches live state.

  1. Label every directional decision (taken AND gated-out "misses") with the realized outcome:
     did price touch take-profit before stop-loss within the horizon? (timeout => sign of return)
  2. Score calibration: Brier score of Jev's raw direction prob and of our calibrated prob,
     reliability table by probability bucket, hit rate of fills vs misses.
  3. Fit a Platt calibrator (logit-linear) on the labeled set.
  4. Write a PROPOSED schema vN+1 to schemas/proposals/ plus a markdown report.

Promotion is a separate, explicit operator command and requires: candidate Brier <= current Brier
on the most recent 30% of samples (holdout), at least 200 samples, and --i-approve.
The review can NEVER loosen config/limits.toml; it does not read or write that file.

  python -m agent.review run --journal data/journal.jsonl --schema schemas/BTC.json
  python -m agent.review promote --proposal schemas/proposals/BTC.v2.json --schema schemas/BTC.json --i-approve
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from .jev_schema import JevSchema, load_schema
from .journal import Journal

MIN_SAMPLES_TO_PROMOTE = 200


def label_decisions(rows: list[dict], symbol: str) -> list[dict]:
    marks = [(r["ts_ms"], r["mid"]) for r in rows if r["kind"] == "mark" and r["symbol"] == symbol]
    ts = [m[0] for m in marks]
    out = []
    for r in rows:
        if r["kind"] != "decision" or r.get("symbol") != symbol or "jev" not in r:
            continue
        d = r["jev"]["direction"]["value"]
        if d == "neutral":
            continue
        entry, t0 = r["mid"], r["ts_ms"]
        tp, sl, horizon = r["tp_bps"] / 1e4, r["sl_bps"] / 1e4, r["horizon_min"] * 60_000
        sgn = 1 if d == "long" else -1
        i = bisect.bisect_right(ts, t0)
        outcome, last = None, None
        while i < len(marks) and marks[i][0] <= t0 + horizon:
            ret = sgn * (marks[i][1] / entry - 1)
            last = ret
            if ret >= tp:
                outcome = 1
                break
            if ret <= -sl:
                outcome = 0
                break
            i += 1
        if outcome is None:
            if i >= len(marks) and (not marks or marks[-1][0] < t0 + horizon):
                continue  # horizon not yet elapsed: unlabeled, excluded (no peeking at partial data)
            outcome = 1 if (last or 0) > 0 else 0
        taken = r["action"] in ("enter_long", "enter_short")
        out.append({"ts_ms": t0, "p_raw": r["jev"]["direction"]["prob"], "p_cal": r.get("p_cal") or None,
                    "y": outcome, "taken": taken, "reason": r["reason"], "q": r["jev"]["setup_quality"]["value"]})
    return out


def brier(ps: list[float], ys: list[int]) -> float:
    return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ps) if ps else float("nan")


def fit_platt(ps: list[float], ys: list[int], iters: int = 500, lr: float = 0.1) -> tuple[float, float]:
    """Logistic regression of y on logit(p). Plain gradient descent; small data, no deps."""
    xs = [math.log(min(max(p, 1e-4), 1 - 1e-4) / (1 - min(max(p, 1e-4), 1 - 1e-4))) for p in ps]
    a, b, n = 1.0, 0.0, len(xs)
    for _ in range(iters):
        ga = gb = 0.0
        for x, y in zip(xs, ys):
            pr = 1 / (1 + math.exp(-(a * x + b)))
            ga += (pr - y) * x
            gb += pr - y
        a -= lr * ga / n
        b -= lr * gb / n
    return a, b


def apply_platt(p: float, a: float, b: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return 1 / (1 + math.exp(-(a * math.log(p / (1 - p)) + b)))


def reliability(ps: list[float], ys: list[int], edges=(0.5, 0.6, 0.7, 0.8, 0.9, 1.01)) -> list[tuple[str, int, float, float]]:
    rows = []
    for lo, hi in zip(edges, edges[1:]):
        idx = [i for i, p in enumerate(ps) if lo <= p < hi]
        if idx:
            rows.append((f"[{lo:.1f},{min(hi,1):.1f})", len(idx), sum(ps[i] for i in idx) / len(idx),
                         sum(ys[i] for i in idx) / len(idx)))
    return rows


def run_review(journal: str, schema_path: str, out_dir: str = "schemas/proposals", report_dir: str = "reports") -> dict:
    schema = load_schema(schema_path)
    rows = list(Journal(journal).read())
    lab = label_decisions(rows, schema.symbol)
    fills = [r for r in rows if r["kind"] == "fill" and r["fill"]["symbol"] == schema.symbol]
    ps, ys = [l["p_raw"] for l in lab], [l["y"] for l in lab]
    n = len(lab)
    result: dict = {"symbol": schema.symbol, "n_labeled": n, "n_fills": len(fills),
                    "schema_version": schema.version}
    if n == 0:
        result["note"] = "no labeled decisions"
        _write_report(result, [], schema, report_dir)
        return result

    split = int(n * 0.7)
    a, b = fit_platt(ps[:split], ys[:split]) if split >= 20 else (1.0, 0.0)
    hold_p, hold_y = ps[split:], ys[split:]
    result.update({
        "brier_raw_all": brier(ps, ys),
        "brier_raw_holdout": brier(hold_p, hold_y),
        "brier_platt_holdout": brier([apply_platt(p, a, b) for p in hold_p], hold_y),
        "base_rate": sum(ys) / n,
        "hit_rate_taken": _rate([l for l in lab if l["taken"]]),
        "hit_rate_missed": _rate([l for l in lab if not l["taken"]]),
        "platt": {"a": a, "b": b, "n": split},
        "fees_paid": sum(f["fill"]["fee"] for f in fills),
    })
    # Worst misses: confident and wrong. These are what the next schema rewrite should address.
    worst = sorted((l for l in lab if l["y"] == 0), key=lambda l: -l["p_raw"])[:10]
    proposal = replace(schema, version=schema.version + 1,
                       calibrator={"a": a, "b": b, "n": split, "fitted_utc": _now()})
    out = Path(out_dir) / f"{schema.symbol}.v{proposal.version}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(proposal.to_json())
    result["proposal"] = str(out)
    _write_report(result, worst, schema, report_dir, reliability(ps, ys))
    return result


def promote(proposal_path: str, schema_path: str, journal: str, approve: bool) -> str:
    cand, cur = load_schema(proposal_path), load_schema(schema_path)
    if cand.symbol != cur.symbol or cand.version != cur.version + 1:
        raise SystemExit("proposal does not follow current schema")
    for f in ("allowed_directions", "position_frac_cap", "stop_loss_bps", "take_profit_bps"):
        if getattr(cand, f) != getattr(cur, f):
            raise SystemExit(f"proposal changes risk field {f}; that needs a human-authored change, not a nightly promote")
    lab = label_decisions(list(Journal(journal).read()), cur.symbol)
    if len(lab) < MIN_SAMPLES_TO_PROMOTE:
        raise SystemExit(f"only {len(lab)} labeled samples; need {MIN_SAMPLES_TO_PROMOTE}")
    hold = lab[int(len(lab) * 0.7):]
    ys = [l["y"] for l in hold]
    c = cand.calibrator
    b_cand = brier([apply_platt(l["p_raw"], c["a"], c["b"]) for l in hold], ys)
    k = cur.calibrator
    b_cur = brier([apply_platt(l["p_raw"], k["a"], k["b"]) if k else 0.5 + 0.5 * (l["p_raw"] - 0.5) for l in hold], ys)
    if b_cand > b_cur:
        raise SystemExit(f"candidate Brier {b_cand:.4f} worse than current {b_cur:.4f}; not promoting")
    if not approve:
        return f"would promote: Brier {b_cur:.4f} -> {b_cand:.4f}. Re-run with --i-approve."
    Path(schema_path + f".v{cur.version}.bak").write_text(cur.to_json())
    Path(schema_path).write_text(cand.to_json())
    return f"promoted {cur.symbol} v{cur.version} -> v{cand.version} (Brier {b_cur:.4f} -> {b_cand:.4f})"


def _rate(xs: list[dict]) -> float | None:
    return sum(x["y"] for x in xs) / len(xs) if xs else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write_report(res: dict, worst: list[dict], schema: JevSchema, report_dir: str, rel=None) -> None:
    Path(report_dir).mkdir(parents=True, exist_ok=True)
    lines = [f"# Nightly review {schema.symbol} (schema v{schema.version}) {_now()}", ""]
    lines += [f"- {k}: {v:.4f}" if isinstance(v, float) else f"- {k}: {v}" for k, v in res.items()]
    if rel:
        lines += ["", "| bucket | n | mean p | hit rate |", "|---|---|---|---|"]
        lines += [f"| {b} | {n} | {mp:.3f} | {hr:.3f} |" for b, n, mp, hr in rel]
    if worst:
        lines += ["", "## Confident misses (rewrite targets)", ""]
        lines += [f"- t={w['ts_ms']} p={w['p_raw']:.2f} q={w['q']} taken={w['taken']} reason={w['reason']}" for w in worst]
    (Path(report_dir) / f"review_{schema.symbol}_v{schema.version}.md").write_text("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--journal", required=True); r.add_argument("--schema", required=True)
    p = sub.add_parser("promote"); p.add_argument("--proposal", required=True); p.add_argument("--schema", required=True)
    p.add_argument("--journal", required=True); p.add_argument("--i-approve", action="store_true")
    a = ap.parse_args()
    if a.cmd == "run":
        print(json.dumps(run_review(a.journal, a.schema), indent=2, default=str))
    else:
        print(promote(a.proposal, a.schema, a.journal, a.i_approve))


if __name__ == "__main__":
    main()
