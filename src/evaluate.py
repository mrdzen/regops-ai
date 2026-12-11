"""Evaluation (the ONLY module that reads golden/expected.json).

How it works:
- Reads results/cases/*.json produced by src.investigate (it never runs the investigation itself).
- Writes the aggregate artifacts required by the spike: results/facts.jsonl, comparisons.json,
  evidence.jsonl, reports.jsonl, extraction_matrix.json, acquisition.json and evaluation.json.
- Scores each case: status, original/revised/delta (exact Decimal equality), forbidden future accessions
  for cutoff controls, and, for the trap, that the alternative-period comparison is rejected.
Usage: uv run python -m src.evaluate --results results/

Eval-set scoring (SPEC-004, `--score <eval dir>`): reads `<dir>/golden.json` and every run directory under
`<dir>/results/` (baseline per-case outputs or agent reports), writes `<dir>/score/<label>.json` per run (eval3 shape),
`<dir>/summary.json` (strategies against the baseline, spread across runs, the hypothesis criterion, the ADR-001
threshold, costs, cause scores from `<dir>/cause_scores.json` when present) and `<dir>/RESULTS.md`, generated from the
summary. A run label `<strategy>-run<N>` groups repeated runs of one strategy, ordered by N. A case whose id starts
with `C` is a control (the case-id rule of every eval set). `DELTA_TOLERANCE` is an absolute USD amount: every eval
case so far is in USD, and a future non-USD case must carry its own tolerance in its golden brief (fresh-eval skill).
Usage: uv run python -m src.evaluate --score benchmarks/eval4
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any, get_args

from src.models import Status
from src.sec_client import write_atomic

ROOT = Path(__file__).resolve().parent.parent


def _load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _main_comparison(output: dict[str, Any]) -> dict[str, Any] | None:
    """The comparison a baseline per-case output reports on (`report.comparison_id`)."""
    cid = output["report"]["comparison_id"]
    return next((c for c in output["comparisons"] if c["comparison_id"] == cid), None)


def golden_entry(golden: dict[str, Any], report: dict[str, Any]) -> dict[str, Any] | None:
    """The golden answer for a run: by case id, then by its base case; P01_FILED is scored against P01."""
    cid = report["case_id"]
    return (
        golden.get(cid)
        or golden.get(report.get("base_case") or "", None)
        or (golden.get("P01") if cid == "P01_FILED" else None)
    )


def score_case(output: dict[str, Any], g: dict[str, Any]) -> dict[str, bool]:
    """Checks of one per-case output against its golden entry. Pure: no I/O. Values are compared as exact Decimals."""
    r = output["report"]
    cid = r["case_id"]
    main_c = _main_comparison(output)
    checks: dict[str, bool] = {}
    if "status" in g:
        checks["status"] = r["status"] == g["status"]
    if "status_any_of" in g:
        checks["status"] = r["status"] in g["status_any_of"]
    if main_c and "original" in g and r["status"] != "not_comparable":
        checks["original"] = bool(main_c["original"]) and Decimal(main_c["original"]["value"]) == Decimal(g["original"])
        checks["revised"] = bool(main_c["revised"]) and Decimal(main_c["revised"]["value"]) == Decimal(g["revised"])
        checks["delta"] = main_c["delta"] is not None and Decimal(main_c["delta"]) == Decimal(g["delta"])
        accs = g.get("accessions", {})
        if "original" in accs:
            checks["original_accession"] = (
                bool(main_c["original"]) and main_c["original"]["source"]["accession"] == accs["original"]
            )
        if "original_candidate" in accs:
            checks["original_accession"] = (
                bool(main_c["original"]) and main_c["original"]["source"]["accession"] == accs["original_candidate"]
            )
        if "revised" in accs:
            checks["revised_accession"] = (
                bool(main_c["revised"]) and main_c["revised"]["source"]["accession"] == accs["revised"]
            )
    if "forbidden_accessions" in g:
        seen = {f["source"]["accession"] for f in output["facts"]} | {e["accession"] for e in output["evidence"]}
        checks["no_future_filings_used"] = not (seen & set(g["forbidden_accessions"]))
    if cid == "N01_TRAP":
        checks["alt_period_rejected"] = (
            main_c is not None
            and main_c["status"] == "not_comparable"
            and Decimal(main_c["revised"]["value"]) == Decimal(g["other_value"])
        )
    return checks


# --- eval-set scoring (SPEC-004) --------------------------------------------------------------------------------------

STATUSES = frozenset(get_args(Status))
ANSWERS = frozenset({"confirmed_correction", "no_correction_found"})  # committed answers: a mismatch is wrong
DELTA_TOLERANCE = Decimal(1)  # documented rounding differences only (eval3 E43)
OUTCOMES = ("correct", "safe_miss", "wrong", "error")
CAUSE_SCORES = ("supports", "does_not_support", "other_correction")
METRIC_KEYS = (
    "routing",
    "sec_requests",
    "tool_calls",
    "cycles",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "duration_s",
    "resumed",
)


def _status(s: str) -> str:
    if s not in STATUSES:
        raise ValueError(f"unknown status {s!r}")
    return s


def load_eval_golden(path: Path) -> dict[str, dict[str, Any]]:
    """Golden answers of an eval set (`golden.json`, by case id). Only this module may read golden files. A golden
    confirmation without a delta is refused: the gap is fixed in the golden file, not counted against the system."""
    data = _load(path)
    cases: dict[str, dict[str, Any]] = data.get("cases", data)
    for cid, g in cases.items():
        if _status(g["expected"]) == "confirmed_correction" and g.get("delta") is None:
            raise ValueError(f"golden {cid}: confirmed_correction with no delta")
    return cases


def result_view(output: dict[str, Any]) -> dict[str, Any]:
    """One shape for a baseline per-case output (`src.investigate`), an agent report (`src.agent.run`) or an error
    file of either: status, delta, reason, limits, baseline status, cost and counters."""
    if "report" in output:
        r = output["report"]
        main_c = _main_comparison(output)
        return {
            "case_id": r["case_id"],
            "status": _status(r["status"]),
            "baseline_status": r["status"],
            "delta": main_c and main_c["delta"],
            "reason": main_c and main_c["reason"],
            "limits": r.get("limitations", []),
            "sec_requests": (output.get("sec_requests_this_run") or {}).get("network"),
            "claim_support": [],
        }
    if "agent" in output:
        ag, cmp = output["agent"], output["comparison"]
        return {
            "case_id": output["case_id"],
            "status": _status(output["status"]),
            "baseline_status": output["baseline_status"],
            "routing": output.get("routing"),
            "delta": cmp.get("delta"),
            "reason": cmp.get("reason"),
            "limits": output.get("limitations", []),
            "sec_requests": ag["sec_requests"],
            "tool_calls": ag["tool_calls"],
            "cycles": ag["cycles"],
            "input_tokens": ag["input_tokens"],
            "output_tokens": ag["output_tokens"],
            "cost_usd": ag["cost_usd"],
            "duration_s": output.get("duration_s"),
            "resumed": bool(output.get("resumed")),  # absent in reports written before SPEC-009: not resumed
            "claim_support": [c.get("support") for c in output["cause"]["claims"]],
        }
    if "error" in output:
        return {"case_id": output["case_id"], "status": "error", "claim_support": []}
    raise ValueError(f"not a result file: keys {sorted(output)}")


def load_run(results_dir: Path) -> dict[str, dict[str, Any]]:
    """Result views of one run directory by case id; a successful re-run supersedes the case's error file."""
    views: dict[str, dict[str, Any]] = {}
    errors: dict[str, dict[str, Any]] = {}
    for p in sorted(results_dir.glob("*.json")):
        v = result_view(_load(p))
        target = errors if p.name.endswith(".error.json") else views
        if v["case_id"] in target:
            raise ValueError(f"two results for {v['case_id']} in {results_dir}")
        target[v["case_id"]] = v
    return errors | views


def case_outcome(g: dict[str, Any], v: dict[str, Any] | None) -> tuple[str, str | None]:
    """-> (outcome, match). `error` (no result, an error file or status `error`) is technical, never a safe miss."""
    expected = _status(g["expected"])
    if v is None or v["status"] == "error":
        return "error", None
    system = _status(v["status"])
    if system == expected:
        if system != "confirmed_correction":
            return "correct", None
        if v.get("delta") is None:
            return "wrong", None
        diff = abs(Decimal(v["delta"]) - Decimal(g["delta"]))
        if diff == 0:
            return "correct", "exact"
        return ("correct", "within_tolerance") if diff <= DELTA_TOLERANCE else ("wrong", None)
    return ("wrong", None) if system in ANSWERS else ("safe_miss", None)


def score_run(golden: dict[str, dict[str, Any]], views: dict[str, dict[str, Any]], note: str = "") -> dict[str, Any]:
    """Score of one run in the eval3 shape (`note`, `summary`, `cases`), plus `match` and per-case metrics."""
    extra = sorted(set(views) - set(golden))
    if extra:
        raise ValueError(f"results not in golden: {extra}")
    cases: dict[str, dict[str, Any]] = {}
    for cid, g in golden.items():
        v = views.get(cid)
        out, match = case_outcome(g, v)
        v = v or {"status": "error", "claim_support": []}
        cases[cid] = {
            "expected": g["expected"],
            "system": v["status"],
            "golden_delta": g.get("delta"),
            "system_delta": v.get("delta"),
            "conf": g.get("confidence"),
            "outcome": out,
            "match": match,
            "reason": v.get("reason"),
            "limits": v.get("limits", []),
            "baseline_status": v.get("baseline_status"),
            "metrics": {k: v.get(k) for k in METRIC_KEYS},
            "claim_support": v["claim_support"],
        }
    oc = Counter(c["outcome"] for c in cases.values())
    mc = Counter(c["match"] for c in cases.values())
    summary = {
        "n": len(cases),
        **{o: oc[o] for o in OUTCOMES},
        "exact": mc["exact"],
        "within_tolerance": mc["within_tolerance"],
        "insufficient_evidence": sum(c["system"] == "insufficient_evidence" for c in cases.values()),
    }
    score = {"note": note, "summary": summary, "cases": cases}
    check_denominators(score, golden)
    return score


def check_denominators(score: dict[str, Any], golden: dict[str, dict[str, Any]]) -> None:
    """Cases in golden = cases scored = sum of outcomes; otherwise the scoring is refused."""
    n, cases = len(golden), score["cases"]
    total = sum(score["summary"][o] for o in OUTCOMES)
    recount = Counter(c["outcome"] for c in cases.values())
    if (
        set(cases) != set(golden)
        or total != n
        or score["summary"]["n"] != n
        or any(recount[o] != score["summary"][o] for o in OUTCOMES)
    ):
        raise ValueError(f"denominators do not add up: golden {n}, scored {len(cases)}, outcomes {total}")


def _confirmed_right(score: dict[str, Any], cid: str) -> bool:
    c = score["cases"][cid]
    return bool(c["system"] == "confirmed_correction" and c["outcome"] == "correct")


def against(base: dict[str, Any], other: dict[str, Any]) -> dict[str, list[str]]:
    """Cases a run gains (correct where the baseline is not), loses, and gets wrong where the baseline does not."""
    b, o = base["cases"], other["cases"]
    return {
        "gained": [k for k in o if o[k]["outcome"] == "correct" and b[k]["outcome"] != "correct"],
        "lost": [k for k in o if o[k]["outcome"] != "correct" and b[k]["outcome"] == "correct"],
        "new_wrong": [k for k in o if o[k]["outcome"] == "wrong" and b[k]["outcome"] != "wrong"],
    }


def spread(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Cases whose status, or confirmed delta, differs between repeated runs of one strategy."""

    def answer(c: dict[str, Any]) -> tuple[str, Decimal | None]:
        confirmed = c["system"] == "confirmed_correction" and c["system_delta"] is not None
        return c["system"], Decimal(c["system_delta"]) if confirmed else None

    ids = list(runs[0]["cases"])
    return {"runs": len(runs), "cases": [k for k in ids if len({answer(r["cases"][k]) for r in runs}) > 1]}


def criterion(base: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The SPEC-004 hypothesis criterion, fixed before the run. `failed`: a wrong answer the baseline does not give,
    in any run. `held`: run 1 gives a correct confirmation the baseline does not, confirmed correctly in at least two
    runs. Otherwise `not_shown`."""
    new_wrong = sorted({k for r in runs for k in against(base, r)["new_wrong"]})
    if new_wrong:
        return {"verdict": "failed", "cases": [], "new_wrong": new_wrong}
    held = [
        k
        for k in runs[0]["cases"]
        if _confirmed_right(runs[0], k)
        and not _confirmed_right(base, k)
        and sum(_confirmed_right(r, k) for r in runs) >= 2
    ]
    return {"verdict": "held" if held else "not_shown", "cases": held, "new_wrong": []}


def adr_threshold(base: dict[str, Any]) -> dict[str, Any]:
    """ADR-001 threshold for strategy A: any false confirmation, or `insufficient_evidence` in more than 40%."""
    false_conf = [
        k for k, c in base["cases"].items() if c["system"] == "confirmed_correction" and c["outcome"] == "wrong"
    ]
    n, ins = base["summary"]["n"], base["summary"]["insufficient_evidence"]
    return {
        "n": n,
        "insufficient_evidence": ins,
        "false_confirmations": false_conf,
        "triggered": bool(false_conf) or ins * 5 > n * 2,
    }


def run_metrics(score: dict[str, Any]) -> dict[str, Any]:
    """Totals over the cases that report each counter; latency as median and p95 (nearest rank) with n, over runs
    that were not resumed (a resumed run reports only its last part); `n_resumed` counts the others."""
    ms = [c["metrics"] for c in score["cases"].values()]

    def total(k: str) -> int | None:
        vals = [m[k] for m in ms if m.get(k) is not None]
        return sum(vals) if vals else None

    costs = [Decimal(m["cost_usd"]) for m in ms if m.get("cost_usd") is not None]
    timed = [m for m in ms if m.get("duration_s") is not None]
    durs = sorted(m["duration_s"] for m in timed if not m.get("resumed"))
    return {
        "agent_routed": sum(m.get("routing") not in (None, "deterministic") for m in ms),
        "cost_usd": str(sum(costs, Decimal(0))) if costs else None,
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "tool_calls": total("tool_calls"),
        "sec_requests": total("sec_requests"),
        "duration_s": (
            {"n": len(durs), "median": round(statistics.median(durs), 3), "p95": durs[math.ceil(0.95 * len(durs)) - 1]}
            if durs
            else None
        ),
        "n_resumed": sum(bool(m.get("resumed")) for m in timed),
    }


def cause_aggregates(
    golden: dict[str, dict[str, Any]], scores: dict[str, dict[str, Any]], cause_scores: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    """Hand scores of kept cause claims, by score and by the code label (`quoted` / `cited_unverified`). A claim is
    `<case_id>` plus its index among the case's kept claims; a score for a claim not in the run, or a second score for
    one claim, is refused. `scored` is the coverage: claims scored of the run's kept claims."""
    disclosed = [k for k, g in golden.items() if g["expected"] == "confirmed_correction" and g.get("cause")]
    out: dict[str, Any] = {}
    for label, entries in cause_scores.items():
        if label not in scores:
            raise ValueError(f"cause scores for a run that is not scored: {label}")
        claims: dict[str, Counter[str]] = {}
        supported: set[str] = set()
        seen: set[tuple[str, int]] = set()
        for e in entries:
            case = scores[label]["cases"].get(e["case_id"])
            if case is None or not 0 <= e["claim"] < len(case["claim_support"]):
                raise ValueError(f"{label}: claim {e['case_id']}#{e['claim']} is not in the run")
            if (e["case_id"], e["claim"]) in seen:
                raise ValueError(f"{label}: claim {e['case_id']}#{e['claim']} is scored twice")
            seen.add((e["case_id"], e["claim"]))
            if e["score"] not in CAUSE_SCORES:
                raise ValueError(f"{label}: unknown cause score {e['score']!r}")
            claims.setdefault(e["score"], Counter())[case["claim_support"][e["claim"]]] += 1
            if e["score"] == "supports":
                supported.add(e["case_id"])
        out[label] = {
            "claims": {k: dict(v) for k, v in claims.items()},
            "cases_supported": {"n": len(supported & set(disclosed)), "of": len(disclosed)},
            "scored": {"n": len(seen), "of": sum(len(c["claim_support"]) for c in scores[label]["cases"].values())},
        }
    return out


def _strategy(label: str) -> str:
    return label.rsplit("-run", 1)[0]


def _run_order(label: str) -> tuple[str, int]:
    """Sort key: strategy, then run number (`c-run2` before `c-run10`); a label without `-run<N>` sorts as run 0."""
    strategy, _, n = label.rpartition("-run")
    return (strategy, int(n)) if strategy and n.isdigit() else (label, 0)


def summarize(
    golden: dict[str, dict[str, Any]],
    scores: dict[str, dict[str, Any]],
    *,
    baseline: str,
    pre_rule: str,
    candidate: str,
    cause_scores: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """All runs of one eval set: counts with denominators, answered-only quality, controls (`C` case ids), metrics,
    every run against the baseline, spread per strategy, the hypothesis criterion and the ADR threshold."""
    for s in scores.values():
        check_denominators(s, golden)
    base = scores[baseline]
    strategies: dict[str, list[str]] = {}
    for label in sorted(scores, key=_run_order):
        strategies.setdefault(_strategy(label), []).append(label)
    runs = {}
    for label, s in scores.items():
        cs = s["cases"]
        answered = [c for c in cs.values() if c["system"] in ANSWERS]
        controls = [c for k, c in cs.items() if k.startswith("C")]
        runs[label] = {
            **s["summary"],
            "answered": {"n": len(answered), "correct": sum(c["outcome"] == "correct" for c in answered)},
            "controls": {"n": len(controls), "correct": sum(c["outcome"] == "correct" for c in controls)},
            "metrics": run_metrics(s),
        }
    out: dict[str, Any] = {
        "baseline": baseline,
        "expected_confirmed": sum(g["expected"] == "confirmed_correction" for g in golden.values()),
        "strategies": strategies,
        "runs": runs,
        "against_baseline": {k: against(base, s) for k, s in scores.items() if k != baseline},
        "spread": {k: spread([scores[x] for x in v]) for k, v in strategies.items() if len(v) > 1},
        "adr_threshold": adr_threshold(base),
    }
    if pre_rule in scores:
        out["value_rule_only"] = [
            k for k in base["cases"] if _confirmed_right(base, k) and not _confirmed_right(scores[pre_rule], k)
        ]
    if candidate in strategies:
        out["criterion"] = criterion(base, [scores[x] for x in strategies[candidate]])
    if cause_scores:
        out["causes"] = cause_aggregates(golden, scores, cause_scores)
    return out


def render_results(summary: dict[str, Any]) -> str:
    """`RESULTS.md`, generated from `summary.json` only; every count carries its denominator."""

    def of(k: int, n: int) -> str:
        return f"{k} of {n}"

    nc = summary["expected_confirmed"]
    lines = [
        "# Results",
        "",
        "Generated by `uv run python -m src.evaluate --score` from `summary.json`; never edited by hand.",
        "",
        "## Outcomes per run",
        "",
        f"| Run | Correct | Exact | Within ${DELTA_TOLERANCE} | Safe miss | Wrong | Error | Insufficient "
        "| Answered correct | Controls |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, r in summary["runs"].items():
        n, ans, ctl = r["n"], r["answered"], r["controls"]
        lines.append(
            f"| {label} | {of(r['correct'], n)} | {of(r['exact'], nc)} | {of(r['within_tolerance'], nc)} "
            f"| {of(r['safe_miss'], n)} "
            f"| {of(r['wrong'], n)} | {of(r['error'], n)} | {of(r['insufficient_evidence'], n)} "
            f"| {of(ans['correct'], ans['n'])} | {of(ctl['correct'], ctl['n'])} |"
        )
    lines += [
        "",
        f"Exact and Within: of the {nc} cases where golden expects `confirmed_correction`.",
        "",
        f"## Against the baseline ({summary['baseline']})",
        "",
        "| Run | Gained | Lost | New wrong |",
        "|---|---|---|---|",
    ]
    for label, d in summary["against_baseline"].items():
        lines.append(
            f"| {label} | {', '.join(d['gained']) or '-'} | {', '.join(d['lost']) or '-'} "
            f"| {', '.join(d['new_wrong']) or '-'} |"
        )
    if "value_rule_only" in summary:
        lines += ["", f"Confirmed only with the value rule: {', '.join(summary['value_rule_only']) or 'none'}."]
    if summary["spread"]:
        lines += ["", "## Spread across runs", "", "| Strategy | Runs | Cases that differ |", "|---|---|---|"]
        for k, sp in summary["spread"].items():
            lines.append(f"| {k} | {sp['runs']} | {', '.join(sp['cases']) or '-'} |")
    if "criterion" in summary:
        c = summary["criterion"]
        lines += ["", "## Hypothesis criterion", "", f"Verdict: **{c['verdict']}**."]
        lines.append(f"Cases: {', '.join(c['cases']) or '-'}; new wrong: {', '.join(c['new_wrong']) or '-'}.")
    t = summary["adr_threshold"]
    lines += [
        "",
        "## ADR-001 threshold (baseline)",
        "",
        f"`insufficient_evidence`: {of(t['insufficient_evidence'], t['n'])} (limit: more than 40%); false "
        f"confirmations: {', '.join(t['false_confirmations']) or 'none'}; triggered: **{'yes' if t['triggered'] else 'no'}**.",
        "",
        "## Cost and latency",
        "",
        "| Run | Agent-routed | Cost USD | Input tokens | Output tokens | Tool calls | SEC requests "
        "| Duration s (median / p95, n) | Resumed |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for label, r in summary["runs"].items():
        m = r["metrics"]
        d = m["duration_s"]
        dur = f"{d['median']} / {d['p95']}, n={d['n']}" if d else "-"
        cells = [
            m[k] for k in ("agent_routed", "cost_usd", "input_tokens", "output_tokens", "tool_calls", "sec_requests")
        ]
        lines.append(
            f"| {label} | " + " | ".join("-" if x is None else str(x) for x in cells) + f" | {dur} | {m['n_resumed']} |"
        )
    lines += [
        "",
        "Duration: wall time of the agent run; strategy A (`src.investigate`) records none. A resumed run reports only "
        "its last part, so it is left out of median and p95 and counted under Resumed.",
    ]
    if "causes" in summary:
        lines += [
            "",
            "## Causes (hand-scored)",
            "",
            "| Run | Claims scored | Score | Quoted | Cited, unverified | Cases supported |",
            "|---|---|---|---|---|---|",
        ]
        for label, c in summary["causes"].items():
            cs, sc_n = c["cases_supported"], c["scored"]
            for i, sc in enumerate(CAUSE_SCORES):
                by = c["claims"].get(sc, {})
                first = i == 0  # run-level cells only on the run's first row
                lines.append(
                    f"| {label if first else ''} | {of(sc_n['n'], sc_n['of']) if first else ''} | {sc} "
                    f"| {by.get('quoted', 0)} | {by.get('cited_unverified', 0)} "
                    f"| {of(cs['n'], cs['of']) if first else ''} |"
                )
    return "\n".join(lines) + "\n"


def score_eval_dir(eval_dir: Path, *, baseline: str, pre_rule: str, candidate: str) -> dict[str, Any]:
    """Score every run under `<eval_dir>/results/`, then write `score/`, `summary.json` and `RESULTS.md`."""
    golden = load_eval_golden(eval_dir / "golden.json")
    scores: dict[str, dict[str, Any]] = {}
    (eval_dir / "score").mkdir(exist_ok=True)
    for run_dir in sorted(p for p in (eval_dir / "results").iterdir() if p.is_dir()):
        s = score_run(golden, load_run(run_dir), note=f"{eval_dir.name} run {run_dir.name}; scored by src.evaluate")
        write_atomic(eval_dir / "score" / f"{run_dir.name}.json", json.dumps(s, indent=1))
        scores[run_dir.name] = s
        print(f"{run_dir.name:10s} {s['summary']}")
    cs_path = eval_dir / "cause_scores.json"
    summary = summarize(
        golden,
        scores,
        baseline=baseline,
        pre_rule=pre_rule,
        candidate=candidate,
        cause_scores=_load(cs_path) if cs_path.exists() else None,
    )
    write_atomic(eval_dir / "summary.json", json.dumps(summary, indent=1))
    write_atomic(eval_dir / "RESULTS.md", render_results(summary))
    return summary


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/")
    ap.add_argument("--score", metavar="EVAL_DIR", help="score every run under EVAL_DIR/results/ (SPEC-004)")
    ap.add_argument("--baseline", default="a", help="label of the baseline run (strategy A)")
    ap.add_argument("--pre-rule", default="a-1.2", help="label of the baseline run before the value rule")
    ap.add_argument("--candidate", default="c", help="strategy the hypothesis criterion is evaluated for")
    a = ap.parse_args(argv)
    if a.score:
        score_eval_dir(ROOT / a.score, baseline=a.baseline, pre_rule=a.pre_rule, candidate=a.candidate)
        return
    res = ROOT / a.results
    golden = _load(ROOT / "golden" / "expected.json")
    case_files = sorted((res / "cases").glob("*.json"))
    facts, comps, evid, reps, matrix = [], [], [], [], {}
    evaluation = {}
    for p in case_files:
        o = _load(p)
        r = o["report"]
        run = p.name[:-5]
        reps.append({"run": run, **r})
        for f in o["facts"]:
            facts.append({"run": run, **f})
        for c in o["comparisons"]:
            comps.append(
                {
                    "run": run,
                    **{k: v for k, v in c.items() if k not in ("original", "revised")},
                    "original": c["original"]
                    and {k: c["original"][k] for k in ("concept", "value", "dimensions", "scope", "role")}
                    | {"source": c["original"]["source"]},
                    "revised": c["revised"]
                    and {k: c["revised"][k] for k in ("concept", "value", "dimensions", "scope", "role")}
                    | {"source": c["revised"]["source"]},
                }
            )
        for e in o["evidence"]:
            evid.append({"run": run, **e})
        if ".llm" in run or ".withheld" in run:
            continue
        main_c = _main_comparison(o)
        matrix[run] = {
            "methods": Counter(f["source"]["method"] for f in o["facts"]),
            "comparison_methods": main_c
            and [
                main_c["original"] and main_c["original"]["source"]["method"],
                main_c["revised"] and main_c["revised"]["source"]["method"],
            ],
            "pair_label": main_c and main_c["pair_label"],
            "reason": main_c and main_c["reason"],
            "html_fallback_used": bool(o["trace"]["extraction"].get("html_fallback")),
        }
        g = golden_entry(golden, r)
        if g is None:
            continue
        checks = score_case(o, g)
        evaluation[run] = {
            "pass": all(checks.values()),
            "checks": checks,
            "status": r["status"],
            "run_mode": r["run_mode"],
        }
    # LLM runs: status agreement + citation validity (semantic support is a manual review in FINDINGS.md)
    llm_eval = {}
    for p in case_files:
        if ".llm" not in p.name:
            continue
        r = _load(p)["report"]
        llm_eval[p.name[:-5]] = {
            "llm_label": r.get("llm_label"),
            "deterministic_status": r["status"],
            "llm_status": r.get("llm_status"),
            "citation_check": r.get("citation_check"),
            "metrics": r.get("metrics"),
            "withheld": r.get("evidence_withheld"),
        }
    (res / "facts.jsonl").write_text("\n".join(json.dumps(f) for f in facts) + "\n", encoding="utf-8")
    (res / "comparisons.json").write_text(json.dumps(comps, indent=1), encoding="utf-8")
    (res / "evidence.jsonl").write_text("\n".join(json.dumps(e) for e in evid) + "\n", encoding="utf-8")
    (res / "reports.jsonl").write_text("\n".join(json.dumps(x) for x in reps) + "\n", encoding="utf-8")
    (res / "extraction_matrix.json").write_text(json.dumps(matrix, indent=1), encoding="utf-8")
    manifest = _load(res / "fetch_manifest.json") if (res / "fetch_manifest.json").exists() else []
    acq = Counter((m["case_id"], m["kind"].split(".")[0], m["acquisition"]) for m in manifest)
    (res / "acquisition.json").write_text(
        json.dumps(
            {
                "note": "All documents were located from SEC metadata (submissions, filing index.json, FilingSummary.xml) at run time; "
                "no URL from the spec reference section is used by the code. No manual/seeded document list.",
                "mode": "discovery",
                "counts": [{"case": c, "kind": k, "method": m, "n": n} for (c, k, m), n in sorted(acq.items())],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    out = {
        "cases": evaluation,
        "llm_runs": llm_eval,
        "summary": {
            "deterministic_pass": sum(v["pass"] for v in evaluation.values()),
            "deterministic_total": len(evaluation),
        },
    }
    (res / "evaluation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for k, v in evaluation.items():
        print(f"{k:28s} {'PASS' if v['pass'] else 'FAIL'} {v['status']:22s} {v['checks']}")
    print(out["summary"])


if __name__ == "__main__":
    main()
