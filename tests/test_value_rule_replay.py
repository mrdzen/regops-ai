"""SPEC-003 1.2: the value rule on cached filings of seen cases (regression only, never accuracy). Sockets are
blocked. Expected values come from the correction-table rows in the filings, recorded in SPEC-003 Decisions; golden
files are never read. Skipped without fixtures/raw."""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.test_offline_replay import needs_fixtures

ROOT = Path(__file__).resolve().parent.parent
EVAL2 = ROOT / "spikes" / "001-sec-edgar" / "eval2" / "cases_eval2.json"
EVAL3 = ROOT / "spikes" / "001-sec-edgar" / "eval3" / "cases_eval3.json"


def _run(case_id, cases_file, tmp_path):
    from src import investigate

    return investigate.run(
        case_id,
        "offline",
        llm=False,
        cases_file=cases_file,
        out=tmp_path / "cases",
        results_dir=tmp_path / "results",
    )


@needs_fixtures
@pytest.mark.parametrize(
    ("case_id", "cases_file", "delta", "row"),
    [
        # E13: revising 10-Q table block 41, "Previously Report Restatement Adjustments Restated"
        ("E13", EVAL2, Decimal("5675971"), "Net loss (a)(b) ( 38,001,987 ( 5,675,971 ( 32,326,016"),
        # E45: revising 10-K/A table block 554, "As Previously Stated Restatement Adjustments As Restated"
        ("E45", EVAL3, Decimal("-1392298"), "Net income and comprehensive income 3,154,207 ( 1,392,298 1,761,909"),
    ],
)
def test_value_rule_confirms_exact_correction_tables(case_id, cases_file, delta, row, no_network, tmp_path):
    out = _run(case_id, cases_file, tmp_path)
    rep = out["report"]
    assert rep["status"] == "confirmed_correction"
    picked = [c for c in out["comparisons"] if c.status == "candidate_discrepancy"]
    assert [c.delta for c in picked] == [delta]
    texts = {e.evidence_id: e.text for e in out["evidence"]}
    assert any(row in texts[i] for i in rep["confirming_evidence_ids"])


@needs_fixtures
def test_value_rule_does_not_reach_e10(no_network, tmp_path):
    """E10's revising 10-Q has no table row with both compared values (SPEC-003 Decisions)."""
    assert _run("E10", EVAL2, tmp_path)["report"]["status"] == "insufficient_evidence"
