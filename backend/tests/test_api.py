"""SPEC-005 phase 4: the HTTP API without the worker (PostgreSQL and Redis; the queue is a recorder)."""

from __future__ import annotations

import ast
import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.api.deps import VISITOR_COOKIE
from app.api.main import create_app
from app.api.schemas import Report
from app.config import ROOT, Settings
from app.db.models import Investigation
from app.db.session import make_engine, make_sessionmaker
from tests.conftest import redis_url

CASES = {
    "P02": {
        "case_id": "P02",
        "cik": "0000000002",
        "concept_hint": "net income",
        "period": {"kind": "duration", "start": "2024-01-01", "end": "2024-12-31"},
        "unit": "USD",
        "as_of": "2025-05-01",
    },
    "N01": {
        "case_id": "N01",
        "cik": "0000000003",
        "concept_hint": "net income",
        "period": {"kind": "duration", "start": "2023-01-01", "end": "2023-12-31"},
        "unit": "USD",
        "as_of": "2024-05-01",
    },
}


class Queue:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[uuid.UUID] = []
        self.fail = fail

    def __call__(self, run_id: uuid.UUID) -> None:
        if self.fail:
            raise ConnectionError("broker down")
        self.sent.append(run_id)


@pytest.fixture
def settings(tmp_path: Path, migrated_database_url: str, redis_prefix: str) -> Settings:
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        json.dumps(
            {
                "cases": [
                    {"title": "A correction", "description": "d", "case": CASES["P02"], "replay_run_id": None},
                    {"title": "A control", "description": "d", "case": CASES["N01"]},
                ]
            }
        ),
        encoding="utf-8",
    )
    summary = tmp_path / "summary.json"
    summary.write_text(json.dumps({"eval": "eval4", "cases": 38}), encoding="utf-8")
    return Settings(
        database_url=migrated_database_url,
        redis_url=redis_url(),
        redis_key_prefix=redis_prefix,
        cookie_secret="test-secret",
        catalog_file=catalog,
        benchmark_summary=summary,
        rate_limit_visitor_per_hour=5,
        rate_limit_ip_per_hour=100,
    )


@pytest.fixture
def queue() -> Queue:
    return Queue()


@pytest.fixture
def client(settings: Settings, queue: Queue) -> Iterator[TestClient]:
    with TestClient(create_app(settings, enqueue=queue)) as c:
        yield c


def _post(c: TestClient, case_id: str = "P02", **headers: str) -> Any:
    return c.post("/api/v1/investigations", json={"case_id": case_id}, headers=headers)


def _set_run(settings: Settings, run_id: str, **values: Any) -> None:
    engine = make_engine(settings.database_url)
    with make_sessionmaker(engine)() as s:
        s.execute(update(Investigation).where(Investigation.id == uuid.UUID(run_id)).values(**values))
        s.commit()
    engine.dispose()


# --- health, catalog, benchmarks -------------------------------------------------------------------------------------


def test_health_reports_database_and_redis(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "redis": "ok"}


def test_demo_cases_list_the_catalog_in_order(client: TestClient) -> None:
    items = client.get("/api/v1/demo-cases").json()["items"]
    assert [i["case_id"] for i in items] == ["P02", "N01"]
    assert items[0]["inputs"]["as_of"] == "2025-05-01" and items[0]["replay_run_id"] is None


def test_benchmarks_return_the_published_summary(client: TestClient) -> None:
    assert client.get("/api/v1/benchmarks").json() == {"eval": "eval4", "cases": 38}


# --- starting and reading runs ---------------------------------------------------------------------------------------


def test_post_queues_a_run_and_sets_the_visitor_cookie(client: TestClient, queue: Queue) -> None:
    r = _post(client)
    assert r.status_code == 202
    run = r.json()
    assert run["execution_status"] == "queued" and run["result_status"] is None and run["case_id"] == "P02"
    assert r.headers["location"] == f"/api/v1/investigations/{run['id']}"
    assert queue.sent == [uuid.UUID(run["id"])]
    cookie = r.cookies[VISITOR_COOKIE]
    assert "." in cookie
    assert client.get(f"/api/v1/investigations/{run['id']}").json()["execution_status"] == "queued"
    assert [i["id"] for i in client.get("/api/v1/investigations").json()["items"]] == [run["id"]]


def test_the_history_is_per_visitor_and_a_tampered_cookie_starts_a_new_one(settings: Settings, queue: Queue) -> None:
    app = create_app(settings, enqueue=queue)
    with TestClient(app) as a, TestClient(app) as b:
        _post(a)
        assert len(a.get("/api/v1/investigations").json()["items"]) == 1
        assert b.get("/api/v1/investigations").json()["items"] == []
        vid, _, sig = a.cookies[VISITOR_COOKIE].partition(".")
        b.cookies.clear()
        b.cookies.set(VISITOR_COOKIE, f"{vid}.{'0' * len(sig)}")
        r = b.get("/api/v1/investigations")
        assert r.json()["items"] == []
        assert not r.cookies[VISITOR_COOKIE].startswith(vid)


def test_an_unknown_case_is_refused(client: TestClient, queue: Queue) -> None:
    r = _post(client, "NOPE")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert queue.sent == []


def test_a_malformed_body_gets_the_error_shape(client: TestClient) -> None:
    r = client.post("/api/v1/investigations", json={"case_id": "P02", "as_of": "2030-01-01"})
    assert r.status_code == 422
    assert set(r.json()) == {"error"} and r.json()["error"]["code"] == "validation_error"


def test_a_repeated_idempotency_key_returns_the_first_run_and_queues_once(client: TestClient, queue: Queue) -> None:
    first = _post(client, **{"Idempotency-Key": "k-1"})
    again = _post(client, **{"Idempotency-Key": "k-1"})
    assert (first.status_code, again.status_code) == (202, 200)
    assert again.json()["id"] == first.json()["id"]
    assert len(queue.sent) == 1


def test_the_sixth_post_in_an_hour_is_rate_limited(client: TestClient, queue: Queue) -> None:
    for _ in range(5):
        assert _post(client).status_code == 202
    r = _post(client)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) > 0
    assert len(queue.sent) == 5


def test_the_address_limit_applies_across_visitors(settings: Settings, queue: Queue) -> None:
    app = create_app(settings.model_copy(update={"rate_limit_ip_per_hour": 2}), enqueue=queue)
    codes = []
    for _ in range(3):
        with TestClient(app) as fresh:  # a new visitor each time, the same address
            codes.append(_post(fresh).status_code)
    assert codes == [202, 202, 429]


def test_a_queue_failure_answers_503_and_fails_the_run(settings: Settings) -> None:
    with TestClient(create_app(settings, enqueue=Queue(fail=True))) as c:
        r = _post(c)
        assert r.status_code == 503 and r.json()["error"]["code"] == "unavailable"
        runs = c.get("/api/v1/investigations").json()["items"]
        assert [(x["execution_status"], x["result_status"]) for x in runs] == [("failed", None)]


def test_an_unknown_run_is_404(client: TestClient) -> None:
    r = client.get(f"/api/v1/investigations/{uuid.uuid4()}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert client.get("/api/v1/investigations/not-a-uuid").status_code == 422


def test_the_report_of_an_unfinished_run_is_409(client: TestClient) -> None:
    run = _post(client).json()
    r = client.get(f"/api/v1/investigations/{run['id']}/report")
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"


def test_the_report_of_a_completed_run_is_returned_as_stored(client: TestClient, settings: Settings) -> None:
    run = _post(client).json()
    report = sample_report(run["id"])
    _set_run(settings, run["id"], execution_status="completed", report=report, result_status=report["status"])
    r = client.get(f"/api/v1/investigations/{run['id']}/report")
    assert r.status_code == 200
    assert r.json() == report
    assert client.get(f"/api/v1/investigations/{run['id']}").json()["result_status"] == "confirmed_correction"


# --- start-up and boundaries -----------------------------------------------------------------------------------------


def test_the_api_refuses_to_start_without_its_settings(settings: Settings) -> None:
    app = create_app(settings.model_copy(update={"cookie_secret": ""}), enqueue=Queue())
    with pytest.raises(RuntimeError, match="COOKIE_SECRET"), TestClient(app):
        pass


def test_the_api_package_never_imports_the_pipeline() -> None:
    api = ROOT / "backend" / "app" / "api"
    modules = sorted(api.rglob("*.py"))
    assert modules
    for p in modules:
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.ImportFrom):
                name = ("." * node.level) + (node.module or "")
                assert "pipeline" not in name and "agent" not in name, (p.name, name)
            if isinstance(node, ast.Import):
                assert not any("pipeline" in a.name or "agent" in a.name for a in node.names), p.name


def test_the_report_model_accepts_real_agent_reports(tmp_path: Path) -> None:
    """Reports from the agent graph (scripted model, synthetic SEC data), stored as JSON like the worker stores them,
    validate against `Report`: deterministic path, and a run the agent flipped to confirmed."""
    from app.agent.fake import stop_immediately
    from app.agent.graph import run_agent
    from tests.test_agent_graph import CASE, discrepancy, fake_baseline, runtime, unchanged
    from tests.test_agent_graph import test_a_confirming_block_beyond_the_baseline_flips_to_confirmed as flip

    det = run_agent(
        CASE, runtime(tmp_path / "a", stop_immediately(), fake_baseline("no_correction_found", unchanged()))
    )
    agent = run_agent(
        CASE, runtime(tmp_path / "b", stop_immediately(), fake_baseline("insufficient_evidence", discrepancy()))
    )
    for rep in (det, agent):
        Report.model_validate(json.loads(json.dumps(rep, default=str)))
    flip(tmp_path / "c")  # the confirming scenario itself still holds


def sample_report(run_id: str) -> dict[str, Any]:
    return {
        "case_id": "P02",
        "run_id": run_id,
        "run_mode": "live",
        "as_of": "2025-05-01",
        "as_of_convention": "sec_filing_date_inclusive",
        "strategy": "adaptive_agent",
        "routing": "adaptive_agent",
        "routing_reason": "baseline insufficient_evidence",
        "goal": "confirm_and_explain",
        "baseline_status": "insufficient_evidence",
        "status": "confirmed_correction",
        "status_changed_by": "agent_evidence",
        "comparison_id": "c1",
        "comparison": {"status": "candidate_discrepancy", "delta": "-909332"},
        "confirming_evidence_ids": ["ev-1"],
        "limitations": [],
        "stop_reason": "evidence_sufficient",
        "stop_detail": None,
        "cause": {"label": "unknown", "claims": []},
        "evidence": [],
        "agent": {"cycles": 1, "cost_usd": "0.011"},
        "versions": {"graph": "spec-003-v1", "prompt": "agent-v4", "model": "m", "model_label": "live"},
        "duration_s": 41.2,
        "resumed": False,
    }
