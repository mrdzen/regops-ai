"""SPEC-006 phase 1: the typed report and the OpenAPI schema the UI's types are generated from (PostgreSQL, Redis).

The report models describe what the agent writes; these tests hold them to the six recorded replays and to reports
built by the agent graph, and check that the route returns each one unchanged."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.api.main import create_app
from app.api.openapi import dumps, schema
from app.api.schemas import Report, RunEventOut
from app.config import ROOT, Settings
from app.services.demo import seed
from tests.test_api import Queue, _post, _set_run, make_settings, sample_report

RUNS = ROOT / "datasets" / "demo" / "runs"


@pytest.fixture
def settings(tmp_path: Path, migrated_database_url: str, redis_prefix: str) -> Settings:
    return make_settings(tmp_path / "api", migrated_database_url, redis_prefix)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings, enqueue=Queue())) as c:
        yield c


def _round_trip(client: TestClient, sessions: sessionmaker[Session], report: dict[str, Any]) -> Any:
    run = _post(client).json()
    stored = {**report, "run_id": run["id"]}
    _set_run(sessions, run["id"], execution_status="completed", report=stored, result_status=stored["status"])
    r = client.get(f"/api/v1/investigations/{run['id']}/report")
    assert r.status_code == 200, r.text
    assert r.json() == stored
    return r.json()


# --- the six recorded replays ---------------------------------------------------------------------------------------


def test_every_recorded_replay_reads_back_exactly_as_stored(
    client: TestClient, sessions: sessionmaker[Session]
) -> None:
    files = sorted(RUNS.glob("*.json"))
    assert [p.stem for p in files] == ["E65", "N01", "N01_TRAP", "P01_FILED", "P01_PRE", "P02"]
    with sessions() as s:
        seed(s, RUNS)
    for p in files:
        doc = json.loads(p.read_text())
        report = client.get(f"/api/v1/investigations/{doc['run']['id']}/report").json()
        assert report == doc["run"]["report"], p.stem
        for e in doc["events"]:
            RunEventOut.model_validate(e)
        claims = report["cause"]["claims"]
        with_check = [c for c in claims if "quote_check" in c]
        if p.stem == "P02":
            assert len(with_check) == 1 and {"quote_check", "rejected_quote"} <= set(with_check[0])
            assert with_check[0]["support"] == "cited_unverified"
        else:  # no claim gets the optional keys as null
            assert with_check == [] and all("rejected_quote" not in c for c in claims)


# --- reports built by the agent graph -------------------------------------------------------------------------------


def _deterministic(tmp: Path) -> dict[str, Any]:
    from app.agent.fake import stop_immediately
    from app.agent.graph import run_agent
    from tests.test_agent_graph import CASE, fake_baseline, runtime, unchanged

    return run_agent(CASE, runtime(tmp, stop_immediately(), fake_baseline("no_correction_found", unchanged())))


def _confirmed(tmp: Path) -> dict[str, Any]:
    from app.agent.fake import ScriptedChatModel, tool_call
    from app.agent.graph import run_agent
    from tests.test_agent_graph import AMEND, CASE, CONFIRMING_DOC, discrepancy, fake_baseline, runtime
    from tests.test_agent_tools import url

    model = ScriptedChatModel(
        script=[
            tool_call("search_filing_sections", {"accession": AMEND, "terms": ["previously reported"]}, "s"),
            lambda msgs: tool_call(
                "get_evidence",
                {
                    "blocks": [
                        {"accession": AMEND, "block": json.loads(str(msgs[-1].content))["data"]["hits"][0]["block"]}
                    ]
                },
                "g",
            ),
        ]
    )
    base = fake_baseline("insufficient_evidence", discrepancy())
    rep = run_agent(CASE, runtime(tmp, model, base, {url(AMEND, "main.htm"): CONFIRMING_DOC}))
    assert rep["status"] == "confirmed_correction"
    return rep


def _removed_claims(tmp: Path) -> dict[str, Any]:
    from app.agent.fake import ScriptedChatModel
    from app.agent.graph import run_agent
    from tests.test_agent_graph import CASE, discrepancy, fake_baseline, report_call, runtime

    claims = [
        {"statement": "A fabricated citation.", "evidence_ids": ["ev-fabricated"]},
        {"statement": "An uncited claim.", "evidence_ids": [], "quote": "no source"},
    ]
    model = ScriptedChatModel(script=[AIMessage(content="done"), report_call(claims)])
    rep = run_agent(CASE, runtime(tmp, model, fake_baseline("confirmed_correction", discrepancy())))
    assert [c["removed_because"] for c in rep["cause"]["removed_claims"]] == [
        "invalid citations ['ev-fabricated']",
        "no citation",
    ]
    return rep


def _rejected_quote(tmp: Path) -> dict[str, Any]:
    from tests.test_agent_graph import run_with_report

    rep = run_with_report(tmp, ["<copy>", "y" * 400])
    assert rep["cause"]["claims"][1]["quote_check"] == "too_long"
    return rep


def _no_quote(tmp: Path) -> dict[str, Any]:
    from tests.test_agent_graph import run_with_report

    rep = run_with_report(tmp, ["<copy>", None])
    assert rep["cause"]["claims"][1]["quote_check"] == "missing"
    return rep


def _budget_stop(tmp: Path) -> dict[str, Any]:
    from app.agent.budget import Prices
    from app.agent.fake import ScriptedChatModel, tool_call
    from app.agent.graph import run_agent
    from tests.test_agent_graph import CASE, fake_baseline, runtime, unchanged

    dear = Prices(Decimal(200), Decimal(200), True)  # no model call fits the cost limit
    model = ScriptedChatModel(script=[tool_call("list_filings", {}, "1")])
    rep = run_agent(CASE, runtime(tmp, model, fake_baseline("insufficient_evidence", unchanged()), prices=dear))
    assert rep["stop_reason"] == "budget_exhausted" and rep["cause"]["note"].startswith("no explanation")
    return rep


SCENARIOS: dict[str, Callable[[Path], dict[str, Any]]] = {
    "deterministic": _deterministic,
    "confirmed": _confirmed,
    "removed_claims": _removed_claims,
    "rejected_quote": _rejected_quote,
    "no_quote": _no_quote,
    "budget_stop": _budget_stop,
}


@pytest.mark.parametrize("name", SCENARIOS)
def test_agent_graph_reports_validate_and_read_back_unchanged(
    name: str, tmp_path: Path, client: TestClient, sessions: sessionmaker[Session]
) -> None:
    report = json.loads(json.dumps(SCENARIOS[name](tmp_path), default=str))  # stored as the worker stores it
    Report.model_validate(report)
    _round_trip(client, sessions, report)


# --- negatives: the models are strict --------------------------------------------------------------------------------


def test_an_unknown_key_inside_the_comparison_is_refused() -> None:
    rep = sample_report(str(uuid.uuid4()))
    rep["comparison"]["percent_change"] = "340%"
    with pytest.raises(ValidationError, match="percent_change"):
        Report.model_validate(rep)


def test_a_claim_without_a_statement_is_refused() -> None:
    rep = sample_report(str(uuid.uuid4()))
    rep["cause"]["claims"] = [{"evidence_ids": ["e"], "quote": None, "support": "cited_unverified"}]
    with pytest.raises(ValidationError, match="statement"):
        Report.model_validate(rep)


def test_an_event_with_counters_of_another_shape_is_refused() -> None:
    with pytest.raises(ValidationError, match="cost_usd"):
        RunEventOut.model_validate(
            {"seq": 0, "node": "baseline", "summary": {}, "counters": {"cycles": 0}, "created_at": "2026-01-01T00:00Z"}
        )


# --- the OpenAPI schema ---------------------------------------------------------------------------------------------


def test_the_schema_is_built_without_any_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("COOKIE_SECRET", "DATABASE_URL", "REDIS_URL"):
        monkeypatch.setenv(name, "")  # an empty value counts as unset, also over `.env`
    s = schema()
    assert {"RunEventOut", "Counters", "InvestigationOut", "Report", "Claim", "RemovedClaim"} <= set(
        s["components"]["schemas"]
    )
    stream = s["paths"]["/api/v1/investigations/{run_id}/events"]["get"]["responses"]
    items = stream["200"]["content"]["text/event-stream"]["itemSchema"]["oneOf"]
    refs = [i["properties"]["data"]["contentSchema"]["$ref"] for i in items]
    assert refs == ["#/components/schemas/RunEventOut", "#/components/schemas/InvestigationOut"]
    assert set(stream["404"]["content"]) == {"application/json"}  # errors are JSON, not events


def test_the_committed_openapi_json_is_the_apps_schema() -> None:
    committed = ROOT / "frontend" / "openapi.json"
    assert committed.read_text(encoding="utf-8") == dumps(schema()), "run `uv run regops openapi` and commit it"


def test_the_served_schema_is_the_exported_one(client: TestClient) -> None:
    assert client.get("/openapi.json").json() == schema()
