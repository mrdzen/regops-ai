"""SPEC-004 phase 1: the eval scorer in `app/pipeline/evaluate.py` (outcomes, summary, criterion, RESULTS.md, cause scores).

Synthetic golden answers and run outputs only; the eval3 regression reads its golden file through the module's
own loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.config import ROOT
from app.pipeline import evaluate as ev
from tests.conftest import regops

EVAL3 = ROOT / "spikes" / "001-sec-edgar" / "eval3"


def base_out(cid: str, status: str, delta: str | None, limits: tuple[str, ...] = ()) -> dict[str, Any]:
    """A baseline per-case output of `app.pipeline.investigate` (only the fields the scorer reads)."""
    return {
        "report": {
            "case_id": cid,
            "status": status,
            "comparison_id": f"{cid}:x",
            "confirming_evidence_ids": ["ev-1"] if status == "confirmed_correction" else [],
            "limitations": list(limits),
        },
        "comparisons": [
            {"comparison_id": f"{cid}:other", "delta": "999", "reason": "other pair"},
            {"comparison_id": f"{cid}:x", "delta": delta, "reason": "values differ"},
        ],
        "sec_requests_this_run": {"network": 4, "cache_hit": 2},
    }


def agent_out(
    cid: str,
    status: str,
    delta: str | None,
    *,
    baseline_status: str = "insufficient_evidence",
    supports: tuple[str, ...] = (),
    cost: str = "0.02",
    duration: float | None = 1.5,
    resumed: bool | None = None,
) -> dict[str, Any]:
    """An agent report of `app.agent.run` (only the fields the scorer reads); `resumed=None` leaves the field out,
    as in reports written before SPEC-009."""
    out = {
        "case_id": cid,
        "run_id": f"{cid}-abc",
        "routing": "agent",
        "baseline_status": baseline_status,
        "status": status,
        "comparison_id": f"{cid}:x",
        "comparison": {"status": "candidate_discrepancy", "reason": "values differ", "delta": delta},
        "confirming_evidence_ids": [],
        "limitations": ["l1"],
        "cause": {"label": "quoted", "claims": [{"text": "t", "support": s} for s in supports]},
        "agent": {
            "cycles": 1,
            "tool_calls": 3,
            "sec_requests": 2,
            "input_tokens": 100,
            "output_tokens": 20,
            "cost_usd": cost,
        },
        "duration_s": duration,
    }
    return out if resumed is None else out | {"resumed": resumed}


def gold(expected: str, delta: str | None, cause: dict[str, str] | None = None) -> dict[str, Any]:
    return {"expected": expected, "delta": delta, "confidence": "high", "cause": cause}


def outcome(g: dict[str, Any], output: dict[str, Any] | None) -> tuple[str, str | None]:
    return ev.case_outcome(g, None if output is None else ev.result_view(output))


# --- 1.1 outcomes -----------------------------------------------------------------------------------------------------


def test_both_report_shapes_read_the_same() -> None:
    b = ev.result_view(base_out("E1", "confirmed_correction", "-100", ("lim",)))
    a = ev.result_view(agent_out("E1", "confirmed_correction", "-100"))
    assert (b["case_id"], b["status"], b["delta"], b["reason"]) == (
        "E1",
        "confirmed_correction",
        "-100",
        "values differ",
    )
    assert b["limits"] == ["lim"] and b["sec_requests"] == 4 and "confirming_evidence_ids" not in b
    assert (a["case_id"], a["status"], a["delta"], a["baseline_status"]) == (
        "E1",
        "confirmed_correction",
        "-100",
        "insufficient_evidence",
    )
    assert a["cost_usd"] == "0.02" and a["duration_s"] == 1.5 and a["tool_calls"] == 3


def test_exact_delta_is_correct_and_marked_exact() -> None:
    g = gold("confirmed_correction", "-100")
    assert outcome(g, base_out("E1", "confirmed_correction", "-100")) == ("correct", "exact")
    assert outcome(g, agent_out("E1", "confirmed_correction", "-100.00")) == ("correct", "exact")


def test_one_dollar_is_within_tolerance_and_two_dollars_is_wrong() -> None:
    g = gold("confirmed_correction", "75858")
    assert outcome(g, base_out("E1", "confirmed_correction", "75857")) == ("correct", "within_tolerance")
    assert outcome(g, base_out("E1", "confirmed_correction", "75859")) == ("correct", "within_tolerance")
    assert outcome(g, base_out("E1", "confirmed_correction", "75856")) == ("wrong", None)


@pytest.mark.parametrize(
    ("expected", "g_delta", "system", "s_delta"),
    [
        ("no_correction_found", "0", "confirmed_correction", "-100"),  # false confirmation
        ("insufficient_evidence", None, "confirmed_correction", "-100"),  # false confirmation
        ("confirmed_correction", "-100", "confirmed_correction", "-500"),  # wrong delta
        ("confirmed_correction", "-100", "no_correction_found", "0"),  # false "no correction"
        ("insufficient_evidence", None, "no_correction_found", "0"),  # false "no correction"
    ],
)
def test_wrong_answers(expected: str, g_delta: str | None, system: str, s_delta: str) -> None:
    assert outcome(gold(expected, g_delta), base_out("E1", system, s_delta)) == ("wrong", None)


def test_a_golden_confirmation_without_delta_is_refused_at_load(tmp_path: Path) -> None:
    p = tmp_path / "golden.json"
    p.write_text(json.dumps({"cases": {"E1": gold("confirmed_correction", None)}}), encoding="utf-8")
    with pytest.raises(ValueError, match="no delta"):
        ev.load_eval_golden(p)
    p.write_text(json.dumps({"cases": {"E1": gold("confirmed_correction", "-1")}}), encoding="utf-8")
    assert ev.load_eval_golden(p)["E1"]["delta"] == "-1"


def test_a_system_confirmation_without_delta_is_wrong() -> None:
    assert outcome(gold("confirmed_correction", "-100"), base_out("E1", "confirmed_correction", None)) == (
        "wrong",
        None,
    )


@pytest.mark.parametrize("system", ["insufficient_evidence", "not_comparable", "candidate_discrepancy"])
def test_an_abstention_where_golden_confirms_is_a_safe_miss(system: str) -> None:
    assert outcome(gold("confirmed_correction", "-100"), base_out("E1", system, "-100")) == ("safe_miss", None)


def test_an_abstention_where_golden_abstains_is_correct() -> None:
    g = gold("insufficient_evidence", None)
    assert outcome(g, base_out("E1", "insufficient_evidence", "0")) == ("correct", None)
    assert outcome(g, agent_out("E1", "insufficient_evidence", None)) == ("correct", None)


def test_an_error_file_or_a_missing_file_is_error_not_a_safe_miss() -> None:
    g = gold("confirmed_correction", "-100")
    assert outcome(g, {"case_id": "E1", "error": "BudgetExceeded: x"}) == ("error", None)
    assert outcome(g, None) == ("error", None)
    assert outcome(g, base_out("E1", "error", None)) == ("error", None)


def test_an_unknown_status_raises() -> None:
    with pytest.raises(ValueError, match="unknown status"):
        ev.result_view(base_out("E1", "probably_restated", "-1"))
    with pytest.raises(ValueError, match="unknown status"):
        ev.case_outcome(gold("restated", "-1"), ev.result_view(base_out("E1", "confirmed_correction", "-1")))


def write_run(d: Path, outputs: dict[str, dict[str, Any]]) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    for name, o in outputs.items():
        (d / name).write_text(json.dumps(o), encoding="utf-8")
    return d


def test_load_run_prefers_a_rerun_over_its_error_file_and_refuses_duplicates(tmp_path: Path) -> None:
    d = write_run(
        tmp_path / "r",
        {
            "E1.live.error.json": {"case_id": "E1", "error": "x"},
            "E1.live.json": agent_out("E1", "insufficient_evidence", None),
            "E2.live.error.json": {"case_id": "E2", "error": "x"},
        },
    )
    views = ev.load_run(d)
    assert views["E1"]["status"] == "insufficient_evidence" and views["E2"]["status"] == "error"
    write_run(d, {"E1.live.other.json": agent_out("E1", "insufficient_evidence", None)})
    with pytest.raises(ValueError, match="two results for E1"):
        ev.load_run(d)


def test_score_run_counts_add_up_and_a_result_outside_golden_raises() -> None:
    golden = {"E1": gold("confirmed_correction", "-100"), "E2": gold("no_correction_found", "0")}
    views = {"E1": ev.result_view(base_out("E1", "confirmed_correction", "-101"))}
    s = ev.score_run(golden, views)
    assert s["summary"] == {
        "n": 2,
        "correct": 1,
        "safe_miss": 0,
        "wrong": 0,
        "error": 1,
        "exact": 0,
        "within_tolerance": 1,
        "insufficient_evidence": 0,
    }
    assert s["cases"]["E2"]["outcome"] == "error" and s["cases"]["E2"]["system"] == "error"
    views["E9"] = ev.result_view(base_out("E9", "no_correction_found", "0"))
    with pytest.raises(ValueError, match="not in golden"):
        ev.score_run(golden, views)


# --- 1.2 eval3 regression -------------------------------------------------------------------------------------------


@pytest.mark.skipif(not (EVAL3 / "score.json").exists(), reason="eval3 record not present")
def test_scorer_reproduces_the_eval3_score() -> None:
    # Golden files are read only by app/pipeline/evaluate.py: rebuild the two golden fields scoring uses (expected, delta)
    # from the stored eval3 score instead of opening eval3/golden.json.
    stored = json.loads((EVAL3 / "score.json").read_text(encoding="utf-8"))["cases"]
    golden = {cid: gold(want["expected"], want["golden_delta"]) for cid, want in stored.items()}
    score = ev.score_run(golden, ev.load_run(EVAL3 / "results"))
    assert len(stored) == 25 and set(score["cases"]) == set(stored)
    keys = ("expected", "system", "golden_delta", "system_delta", "outcome")
    for cid, want in stored.items():
        assert {k: score["cases"][cid][k] for k in keys} == {k: want[k] for k in keys}, cid


# --- 1.3 summary ----------------------------------------------------------------------------------------------------

GOLDEN = {
    "E1": gold("confirmed_correction", "-100", {"statement": "s", "accession": "a", "quote": "q"}),
    "E2": gold("confirmed_correction", "-200"),
    "E3": gold("no_correction_found", "0"),
    "C1": gold("no_correction_found", "0"),
}
BASE = {
    "E1": base_out("E1", "insufficient_evidence", "-100"),
    "E2": base_out("E2", "confirmed_correction", "-200"),
    "E3": base_out("E3", "insufficient_evidence", "0"),
    "C1": base_out("C1", "no_correction_found", "0"),
}


def agent_run(**over: dict[str, Any]) -> dict[str, dict[str, Any]]:
    run = {
        "E1": agent_out("E1", "insufficient_evidence", "-100"),
        "E2": agent_out("E2", "confirmed_correction", "-200", baseline_status="confirmed_correction"),
        "E3": agent_out("E3", "insufficient_evidence", "0"),
        "C1": agent_out("C1", "no_correction_found", "0", baseline_status="no_correction_found", duration=0.1),
    }
    return run | over


GAIN = agent_out("E1", "confirmed_correction", "-100", supports=("quoted", "cited_unverified"))
WRONG = agent_out("E3", "confirmed_correction", "-5")


def score(run: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return ev.score_run(GOLDEN, {k: ev.result_view(v) for k, v in run.items()})


def scores(runs: dict[str, dict[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    return {label: score(run) for label, run in ({"a": BASE} | runs).items()}


def summarize(golden: dict[str, dict[str, Any]], sc: dict[str, dict[str, Any]], **kw: Any) -> dict[str, Any]:
    return ev.summarize(golden, sc, baseline="a", pre_rule="a-1.2", candidate="c", **kw)


def test_criterion_held_when_run1_gains_a_case_confirmed_in_two_runs() -> None:
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN), "c-run2": agent_run(), "c-run3": agent_run(E1=GAIN)}))
    assert s["criterion"] == {"verdict": "held", "cases": ["E1"], "new_wrong": []}
    assert s["against_baseline"]["c-run1"] == {"gained": ["E1"], "lost": [], "new_wrong": []}
    assert s["spread"]["c"] == {"runs": 3, "cases": ["E1"]}


def test_criterion_not_shown_when_only_one_of_three_runs_confirms() -> None:
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN), "c-run2": agent_run(), "c-run3": agent_run()}))
    assert s["criterion"]["verdict"] == "not_shown"
    s = summarize(GOLDEN, scores({"c-run1": agent_run(), "c-run2": agent_run(), "c-run3": agent_run()}))
    assert s["criterion"] == {"verdict": "not_shown", "cases": [], "new_wrong": []}


def test_criterion_failed_on_a_new_wrong_answer_in_run3() -> None:
    s = summarize(
        GOLDEN,
        scores({"c-run1": agent_run(E1=GAIN), "c-run2": agent_run(E1=GAIN), "c-run3": agent_run(E3=WRONG)}),
    )
    assert s["criterion"] == {"verdict": "failed", "cases": [], "new_wrong": ["E3"]}


def test_strategy_b_is_compared_but_has_no_criterion() -> None:
    s = summarize(GOLDEN, scores({"b-run1": agent_run(E3=WRONG)}))
    assert "criterion" not in s and s["against_baseline"]["b-run1"]["new_wrong"] == ["E3"]
    assert s["strategies"] == {"a": ["a"], "b": ["b-run1"]}


def test_the_same_delta_in_two_formats_is_not_spread() -> None:
    other_format = agent_out("E1", "confirmed_correction", "-100.00")
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN), "c-run2": agent_run(E1=other_format)}))
    assert s["spread"]["c"] == {"runs": 2, "cases": []}


def test_runs_are_ordered_by_run_number() -> None:
    s = summarize(GOLDEN, scores({"c-run10": agent_run(), "c-run2": agent_run(), "c-run1": agent_run(E1=GAIN)}))
    assert s["strategies"]["c"] == ["c-run1", "c-run2", "c-run10"]
    assert s["criterion"]["verdict"] == "not_shown"  # run 1 gains E1, no second run confirms it


def test_value_rule_only_confirmations_come_from_the_pre_rule_run() -> None:
    old = BASE | {"E2": base_out("E2", "insufficient_evidence", "-200")}
    sc = scores({}) | {"a-1.2": score(old)}
    assert summarize(GOLDEN, sc)["value_rule_only"] == ["E2"]


def ins_golden(n: int) -> dict[str, dict[str, Any]]:
    return {f"E{i:02d}": gold("insufficient_evidence", None) for i in range(n)}


@pytest.mark.parametrize(("n_insufficient", "triggered"), [(16, True), (15, False)])
def test_adr_threshold_on_insufficient_share(n_insufficient: int, triggered: bool) -> None:
    golden = ins_golden(38)
    views = {
        cid: ev.result_view(base_out(cid, "insufficient_evidence" if i < n_insufficient else "not_comparable", None))
        for i, cid in enumerate(golden)
    }
    t = summarize(golden, {"a": ev.score_run(golden, views)})["adr_threshold"]
    assert t["insufficient_evidence"] == n_insufficient and t["n"] == 38
    assert t["false_confirmations"] == [] and t["triggered"] is triggered


def test_adr_threshold_on_one_false_confirmation() -> None:
    sc = scores({})
    sc["a"] = score(BASE | {"E3": WRONG})
    t = summarize(GOLDEN, sc)["adr_threshold"]
    assert t["false_confirmations"] == ["E3"] and t["triggered"] is True


def test_a_missing_case_fails_the_denominators_check() -> None:
    sc = scores({"c-run1": agent_run()})
    del sc["c-run1"]["cases"]["E3"]
    with pytest.raises(ValueError, match="denominators"):
        summarize(GOLDEN, sc)


def test_run_metrics_answered_quality_and_controls() -> None:
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN, E3=WRONG)}))
    r = s["runs"]["c-run1"]
    assert r["answered"] == {"n": 4, "correct": 3} and r["controls"] == {"n": 1, "correct": 1}
    m = r["metrics"]
    assert m["cost_usd"] == "0.08" and m["tool_calls"] == 12 and m["input_tokens"] == 400
    assert m["duration_s"] == {"n": 4, "median": 1.5, "p95": 1.5}
    assert s["runs"]["a"]["metrics"]["sec_requests"] == 16 and s["runs"]["a"]["metrics"]["duration_s"] is None


def test_resumed_runs_are_left_out_of_latency_and_counted() -> None:
    resumed = agent_out("E1", "insufficient_evidence", "-100", duration=99.0, resumed=True)
    fresh = agent_out("E3", "insufficient_evidence", "0", duration=1.5, resumed=False)
    m = summarize(GOLDEN, scores({"c-run1": agent_run(E1=resumed, E3=fresh)}))["runs"]["c-run1"]["metrics"]
    assert m["duration_s"] == {"n": 3, "median": 1.5, "p95": 1.5} and m["n_resumed"] == 1
    m = summarize(GOLDEN, scores({"c-run1": agent_run()}))["runs"]["c-run1"]["metrics"]
    assert m["n_resumed"] == 0  # a report without the field counts as not resumed


# --- 1.4 RESULTS.md and cause scores ---------------------------------------------------------------------------------


def test_results_md_tables_carry_the_summary_denominators() -> None:
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN), "c-run2": agent_run()}))
    md = ev.render_results(s)
    assert md.startswith("# ") and "never edited by hand" in md
    outcomes = md.split("## Outcomes per run")[1].split("\n## ")[0]
    rows = {line.split("|")[1].strip(): line for line in outcomes.splitlines() if line.startswith("| ")}
    for label, run in s["runs"].items():
        n = run["n"]
        assert f"| {run['correct']} of {n} |" in rows[label]
        assert f"| {run['wrong']} of {n} |" in rows[label]
    assert f"**{s['criterion']['verdict']}**" in md
    assert f"Within ${ev.DELTA_TOLERANCE}" in outcomes
    n_conf = s["expected_confirmed"]
    assert n_conf == 2 and f"| {s['runs']['c-run1']['exact']} of {n_conf} |" in rows["c-run1"]


def test_cause_scores_aggregate_by_code_label() -> None:
    cs = {
        "c-run1": [
            {"case_id": "E1", "claim": 0, "score": "supports"},
            {"case_id": "E1", "claim": 1, "score": "other_correction"},
        ]
    }
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN)}), cause_scores=cs)
    c = s["causes"]["c-run1"]
    assert c["claims"] == {"supports": {"quoted": 1}, "other_correction": {"cited_unverified": 1}}
    assert c["cases_supported"] == {"n": 1, "of": 1} and c["scored"] == {"n": 2, "of": 2}
    assert "Causes" in ev.render_results(s)


@pytest.mark.parametrize(
    "bad",
    [
        {"c-run1": [{"case_id": "E1", "claim": 2, "score": "supports"}]},  # claim id not in the run
        {"c-run1": [{"case_id": "E2", "claim": 0, "score": "supports"}]},  # case has no kept claim
        {"c-run9": [{"case_id": "E1", "claim": 0, "score": "supports"}]},  # run not scored
        {"c-run1": [{"case_id": "E1", "claim": 0, "score": "maybe"}]},  # unknown score
        {"c-run1": [{"case_id": "E1", "claim": 0, "score": "supports"}] * 2},  # the same claim scored twice
    ],
)
def test_a_cause_score_for_a_claim_not_in_the_run_fails(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN)}), cause_scores=bad)


def test_a_partial_cause_score_reports_its_coverage() -> None:
    cs = {"c-run1": [{"case_id": "E1", "claim": 1, "score": "does_not_support"}]}
    s = summarize(GOLDEN, scores({"c-run1": agent_run(E1=GAIN)}), cause_scores=cs)
    assert s["causes"]["c-run1"]["scored"] == {"n": 1, "of": 2}
    causes = ev.render_results(s).split("## Causes")[1]
    assert causes.count("1 of 2") == 1  # run-level coverage is shown once, on the run's first row


def test_score_cli_writes_scores_summary_and_results(tmp_path: Path) -> None:
    e = tmp_path / "eval"
    e.mkdir()
    (e / "golden.json").write_text(json.dumps({"cases": GOLDEN}), encoding="utf-8")
    write_run(e / "results" / "a", {f"{k}.live.json": v for k, v in BASE.items()})
    write_run(e / "results" / "c-run1", {f"{k}.live.json": v for k, v in agent_run(E1=GAIN).items()})
    r = regops("evaluate", "--score", str(e))
    assert r.exit_code == 0, r.output
    assert json.loads((e / "score" / "c-run1.json").read_text())["summary"]["correct"] == 3
    summary = json.loads((e / "summary.json").read_text())
    assert summary["criterion"]["verdict"] == "not_shown"  # one run cannot confirm a case twice
    assert (e / "RESULTS.md").read_text() == ev.render_results(summary)


# --- results mode: score_case (SPEC-000 3.7) -------------------------------------------------------------------------


def _output(
    status: str = "confirmed_correction",
    delta: str = "-5",
    orig_acc: str = "O",
    rev_acc: str = "R",
    evidence_acc: str = "R",
) -> dict[str, Any]:
    comp = {
        "comparison_id": "T1:O->R",
        "status": "candidate_discrepancy",
        "original": {"value": "10", "source": {"accession": orig_acc}},
        "revised": {"value": "5", "source": {"accession": rev_acc}},
        "delta": delta,
    }
    return {
        "report": {"case_id": "T1", "status": status, "comparison_id": "T1:O->R"},
        "comparisons": [comp],
        "facts": [{"source": {"accession": orig_acc}}, {"source": {"accession": rev_acc}}],
        "evidence": [{"accession": evidence_acc}],
    }


GOLD = {
    "status": "confirmed_correction",
    "original": "10",
    "revised": "5",
    "delta": "-5",
    "accessions": {"original": "O", "revised": "R"},
}


def test_score_case_passes_an_exact_match() -> None:
    checks = ev.score_case(_output(), GOLD)
    assert checks and all(checks.values())


def test_score_case_fails_a_wrong_delta() -> None:
    checks = ev.score_case(_output(delta="-6"), GOLD)
    assert checks["delta"] is False and checks["status"] is True


def test_score_case_accepts_any_listed_status() -> None:
    assert ev.score_case(_output(status="insufficient_evidence"), {"status_any_of": ["insufficient_evidence"]}) == {
        "status": True
    }


def test_score_case_flags_a_forbidden_future_accession() -> None:
    checks = ev.score_case(_output(evidence_acc="FUTURE"), {"forbidden_accessions": ["FUTURE"]})
    assert checks["no_future_filings_used"] is False
