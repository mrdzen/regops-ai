"""SPEC-002 phase 2.5: on real cached filings, the agent with a model that does nothing reproduces baseline A.
Requires fixtures/raw (skipped otherwise); sockets blocked."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agent.budget import Prices
from app.agent.fake import stop_immediately
from app.agent.graph import Runtime, run_agent
from app.config import ROOT
from app.pipeline.investigate import baseline, load_case
from app.pipeline.sec_client import SecClient
from tests.test_offline_replay import needs_fixtures

CASES = [c["case_id"] for c in json.loads((ROOT / "benchmarks" / "dev" / "cases.json").read_text())["cases"]]


@needs_fixtures
@pytest.mark.usefixtures("no_network")
@pytest.mark.parametrize("case_id", CASES)
def test_agent_that_does_nothing_reproduces_baseline(case_id: str, tmp_path: Path) -> None:
    case = load_case(case_id)

    def client() -> SecClient:
        return SecClient(
            offline=True, case_id=case.get("base_case", case_id), run_case=case_id, results_dir=tmp_path / "res"
        )

    base = baseline(case, client())
    model = stop_immediately()
    rt = Runtime(
        client=client(),
        model=model,
        out_dir=tmp_path / "agent",
        prices=Prices.from_env(),
        model_label="fake",
    )
    rep = run_agent(case, rt)
    cmp = base["comparison"]
    assert rep["baseline_status"] == rep["status"] == base["status"]
    assert rep["comparison_id"] == cmp.comparison_id
    assert rep["comparison"]["delta"] == (None if cmp.delta is None else str(cmp.delta))
    assert rep["comparison"]["pair_label"] == cmp.pair_label
    assert rep["confirming_evidence_ids"] == base["confirming_evidence_ids"]
    deterministic = base["status"] in ("no_correction_found", "not_comparable")
    assert rep["routing"] == ("deterministic" if deterministic else "adaptive_agent")
    assert model.calls == (0 if deterministic else 2)
