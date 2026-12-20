"""SPEC-014 2.1: the Item 4.02 relaxation on cached filings of seen cases (regression only, never accuracy). Sockets
are blocked. Expected outcomes come from the filing metadata recorded in SPEC-014 (Problem, Eval Predictions);
golden files are never read. Skipped without fixtures/raw."""

import pytest

from tests.test_offline_replay import ROOT, needs_fixtures

EVAL1 = ROOT / "benchmarks" / "eval1" / "cases_eval.json"
EVAL3 = ROOT / "benchmarks" / "eval3" / "cases_eval3.json"
EVAL4 = ROOT / "benchmarks" / "eval4" / "cases_eval4.json"


def _report(case_id, cases_file, tmp_path):
    from app.pipeline import investigate

    out = investigate.run(
        case_id, "offline", cases_file=cases_file, out=tmp_path / "cases", results_dir=tmp_path / "results"
    )
    return out["report"]


@needs_fixtures
@pytest.mark.parametrize(
    ("case_id", "cases_file", "amended"),
    [
        ("E30", EVAL3, "10-K/A"),  # FY2023 10-K/A filed 2025-02-20, notice 2025-01-10
        ("E60", EVAL4, "10-K/A"),  # FY2024 10-K/A filed 2025-07-17, latest notice 2025-07-16
        ("E67", EVAL4, "10-Q/A"),  # Q1 2025 10-Q/A filed on the notice date, 2025-08-18
    ],
)
def test_amended_filing_after_the_notice_gives_no_correction(case_id, cases_file, amended, no_network, tmp_path):
    rep = _report(case_id, cases_file, tmp_path)
    assert rep["status"] == "no_correction_found"
    assert any("Item 4.02" in lim and amended in lim and "unchanged" in lim for lim in rep["limitations"])


@needs_fixtures
@pytest.mark.parametrize(
    ("case_id", "cases_file"),
    [
        ("E03", EVAL1),  # unchanged comparative in a plain 10-Q filed after three notices
        ("E07", EVAL1),  # the 10-K/A was filed before the notice
        ("E79", EVAL4),  # the 10-K/A is for FY2024; the case asks FY2023
    ],
)
def test_the_notice_still_blocks_without_an_amended_filing_for_the_period(case_id, cases_file, no_network, tmp_path):
    assert _report(case_id, cases_file, tmp_path)["status"] == "insufficient_evidence"
