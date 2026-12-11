"""SPEC-005 phase 2: the batch tools share their case options, case-id check and per-case error loop, and one
validator (`CASE`) checks every public case."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.agent import run as agent_cli
from app.config import ROOT
from app.pipeline import investigate
from app.pipeline.batch import run_cases
from app.pipeline.models import CASE
from app.pipeline.sec_client import OfflineMiss

CASE_FILES = [
    ROOT / "cases.json",
    *sorted((ROOT / "spikes" / "001-sec-edgar").glob("eval*/cases_eval*.json")),
    *sorted((ROOT / "benchmarks").glob("*/cases_*.json")),
]
GOOD = {
    "case_id": "T1",
    "cik": "0000000001",
    "concept_hint": "net income",
    "period": {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"},
    "unit": "USD",
    "as_of": "2025-04-30",
}


@pytest.mark.parametrize("path", CASE_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_public_case_validates_unchanged(path: Path) -> None:
    cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    assert cases
    for c in cases:
        assert CASE.validate_python(c) == c, c["case_id"]


def test_a_case_with_an_unknown_key_is_refused() -> None:
    with pytest.raises(ValidationError, match="expected"):
        CASE.validate_python({**GOOD, "expected": "confirmed_correction"})


def test_a_case_with_a_non_iso_period_end_is_refused() -> None:
    with pytest.raises(ValidationError, match="end"):
        CASE.validate_python({**GOOD, "period": {**GOOD["period"], "end": "12/31/2024"}})


def test_load_case_raises_a_lookup_error_for_an_unknown_id(tmp_path: Path) -> None:
    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps({"cases": [GOOD]}), encoding="utf-8")
    with pytest.raises(investigate.UnknownCase):
        investigate.load_case("NOPE", cases)


@pytest.mark.parametrize("main", [investigate.main, agent_cli.main], ids=["investigate", "agent"])
def test_an_unknown_case_id_is_a_usage_error(main, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as e:
        main(["--case", "NOPE", "--mode", "offline"])
    assert e.value.code == 2
    assert "unknown case NOPE" in capsys.readouterr().err


@pytest.mark.parametrize("main", [investigate.main, agent_cli.main], ids=["investigate", "agent"])
def test_no_case_selection_is_a_usage_error(main, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as e:
        main(["--mode", "offline"])
    assert e.value.code == 2
    assert "give --case or --all" in capsys.readouterr().err


def test_run_cases_records_a_failure_and_goes_on(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    done: list[str] = []

    def one(cid: str) -> None:
        if cid == "BAD":
            raise RuntimeError("boom")
        if cid == "MISS":
            raise OfflineMiss("not cached")
        done.append(cid)

    run_cases(["A", "BAD", "MISS", "B"], one, lambda cid: tmp_path / f"{cid}.error.json")
    assert done == ["A", "B"]
    assert json.loads((tmp_path / "BAD.error.json").read_text()) == {"case_id": "BAD", "error": "RuntimeError: boom"}
    assert not (tmp_path / "MISS.error.json").exists()
    err = capsys.readouterr().err
    assert "BAD: ERROR RuntimeError: boom" in err
    assert "MISS: OFFLINE MISS" in err
