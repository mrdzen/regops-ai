"""SPEC-005 phase 4: the HTTP API without the worker (PostgreSQL and Redis; the queue is a recorder)."""

from __future__ import annotations

import ast
import json
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import VISITOR_COOKIE
from app.api.main import create_app
from app.api.schemas import Report
from app.config import ROOT, Settings
from app.db.models import Investigation, RunEvent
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
    return make_settings(tmp_path / "api", migrated_database_url, redis_prefix)


def make_settings(tmp_path: Path, migrated_database_url: str, redis_prefix: str) -> Settings:
    tmp_path.mkdir(parents=True, exist_ok=True)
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


def _set_run(sessions: sessionmaker[Session], run_id: str, **values: Any) -> None:
    with sessions() as s:
        s.execute(update(Investigation).where(Investigation.id == uuid.UUID(run_id)).values(**values))
        s.commit()


# --- health, catalog, benchmarks -------------------------------------------------------------------------------------


def test_health_reports_database_and_redis(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "redis": "ok"}


def test_health_is_503_when_redis_is_unreachable(settings: Settings, queue: Queue) -> None:
    down = settings.model_copy(update={"redis_url": "redis://127.0.0.1:1/0"})
    with TestClient(create_app(down, enqueue=queue)) as c:
        r = c.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "database": "ok", "redis": "error: ConnectionError"}


def test_demo_cases_list_the_catalog_in_order(client: TestClient) -> None:
    items = client.get("/api/v1/demo-cases").json()["items"]
    assert [i["case_id"] for i in items] == ["P02", "N01"]
    assert items[0]["inputs"]["as_of"] == "2025-05-01" and items[0]["replay_run_id"] is None


def test_benchmarks_return_the_published_summary_with_every_key(settings: Settings, queue: Queue) -> None:
    published = ROOT / "benchmarks" / "eval4" / "summary.json"
    real = settings.model_copy(update={"benchmark_summary": published})
    with TestClient(create_app(real, enqueue=queue)) as c:
        r = c.get("/api/v1/benchmarks")
    assert r.status_code == 200
    assert r.json() == json.loads(published.read_text())  # typed parts and passed-through keys alike


def test_a_benchmark_file_of_another_shape_is_a_500_in_the_error_shape(client: TestClient) -> None:
    r = client.get("/api/v1/benchmarks")  # the fixture's stub summary is not an eval summary
    assert r.status_code == 500
    assert r.json() == {
        "error": {"code": "internal_error", "message": "the published benchmark has an unexpected shape"}
    }


def test_a_missing_benchmark_file_is_404(settings: Settings, queue: Queue, tmp_path: Path) -> None:
    gone = settings.model_copy(update={"benchmark_summary": tmp_path / "none.json"})
    with TestClient(create_app(gone, enqueue=queue)) as c:
        assert c.get("/api/v1/benchmarks").status_code == 404


# --- starting and reading runs ---------------------------------------------------------------------------------------


def test_post_queues_a_run_and_sets_the_visitor_cookie(client: TestClient, queue: Queue) -> None:
    r = _post(client)
    assert r.status_code == 202
    run = r.json()
    assert run["execution_status"] == "queued" and run["result_status"] is None and run["case_id"] == "P02"
    assert r.headers["location"] == f"/api/v1/investigations/{run['id']}"
    assert queue.sent == [uuid.UUID(run["id"])]
    assert r.cookies[VISITOR_COOKIE]  # the signed session holding the visitor id
    assert client.get(f"/api/v1/investigations/{run['id']}").json()["execution_status"] == "queued"
    assert [i["id"] for i in client.get("/api/v1/investigations").json()["items"]] == [run["id"]]


def test_the_history_is_per_visitor_and_a_tampered_cookie_starts_a_new_one(settings: Settings, queue: Queue) -> None:
    app = create_app(settings, enqueue=queue)
    with TestClient(app) as a, TestClient(app) as b:
        _post(a)
        assert len(a.get("/api/v1/investigations").json()["items"]) == 1
        assert b.get("/api/v1/investigations").json()["items"] == []
        good = a.cookies[VISITOR_COOKIE]
        b.cookies.clear()
        b.cookies.set(VISITOR_COOKIE, good[:-4] + ("AAAA" if not good.endswith("AAAA") else "BBBB"))  # bad signature
        r = b.get("/api/v1/investigations")
        assert r.json()["items"] == []
        assert r.cookies[VISITOR_COOKIE] != good
        b.cookies.clear()
        b.cookies.set(VISITOR_COOKIE, good)  # the genuine cookie is the same visitor
        assert len(b.get("/api/v1/investigations").json()["items"]) == 1


def test_a_refused_start_still_gives_the_visitor_its_cookie(client: TestClient) -> None:
    r = _post(client, "NOPE")
    assert r.status_code == 422
    assert r.cookies[VISITOR_COOKIE]


def test_the_session_cookie_is_http_only_lax_and_long_lived(client: TestClient) -> None:
    header = _post(client).headers["set-cookie"].lower()
    assert header.startswith(f"{VISITOR_COOKIE}=")
    assert "httponly" in header and "samesite=lax" in header and "max-age=31536000" in header
    assert "secure" not in header  # COOKIE_SECURE is off in the test settings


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


def test_an_idempotency_key_reused_for_another_case_is_refused(client: TestClient, queue: Queue) -> None:
    first = _post(client, "P02", **{"Idempotency-Key": "k-2"})
    other = _post(client, "N01", **{"Idempotency-Key": "k-2"})
    assert (first.status_code, other.status_code) == (202, 422)
    assert other.json()["error"]["code"] == "idempotency_key_reused"
    assert "P02" in other.json()["error"]["message"]
    assert len(queue.sent) == 1


def test_the_sixth_post_in_an_hour_is_rate_limited(client: TestClient, queue: Queue) -> None:
    for _ in range(5):
        assert _post(client).status_code == 202
    r = _post(client)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) > 0
    assert len(queue.sent) == 5


def test_a_retry_with_the_same_key_is_not_counted_by_the_rate_limit(client: TestClient, queue: Queue) -> None:
    first = _post(client, **{"Idempotency-Key": "retry"})
    for _ in range(9):  # well past the limit of 5: every retry answers with the first run
        again = _post(client, **{"Idempotency-Key": "retry"})
        assert (again.status_code, again.json()["id"]) == (200, first.json()["id"])
    for _ in range(4):  # the first run was the only one counted
        assert _post(client).status_code == 202
    assert _post(client).status_code == 429
    assert len(queue.sent) == 5


def test_refused_requests_are_not_counted_by_the_rate_limit(client: TestClient) -> None:
    for _ in range(6):
        assert _post(client, "NOPE").status_code == 422
        assert client.post("/api/v1/investigations", json={"case": "P02"}).status_code == 422
    assert _post(client).status_code == 202


def test_the_api_result_statuses_are_the_pipeline_statuses() -> None:
    """`api/` may not import the pipeline, so the status Literal is repeated there; this keeps the two equal."""
    from typing import get_args

    from app.api.schemas import ResultStatus
    from app.pipeline.models import Status

    assert set(get_args(ResultStatus)) == set(get_args(Status))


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


def test_the_report_of_a_completed_run_is_returned_as_stored(
    client: TestClient, settings: Settings, sessions: sessionmaker[Session]
) -> None:
    run = _post(client).json()
    report = sample_report(run["id"])
    _set_run(sessions, run["id"], execution_status="completed", report=report, result_status=report["status"])
    r = client.get(f"/api/v1/investigations/{run['id']}/report")
    assert r.status_code == 200
    assert r.json() == report
    assert client.get(f"/api/v1/investigations/{run['id']}").json()["result_status"] == "confirmed_correction"


# --- start-up and boundaries -----------------------------------------------------------------------------------------


def test_the_api_refuses_to_start_without_its_settings(settings: Settings) -> None:
    with pytest.raises(RuntimeError, match="COOKIE_SECRET"):
        create_app(settings.model_copy(update={"cookie_secret": ""}), enqueue=Queue())


def test_an_unexpected_error_gets_the_error_shape_and_no_details(settings: Settings, queue: Queue) -> None:
    app = create_app(settings, enqueue=queue)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/boom")
    assert r.status_code == 500
    assert r.json() == {"error": {"code": "internal_error", "message": "internal server error"}}


def test_the_redis_client_has_timeouts(client: TestClient) -> None:
    kwargs = client.app_state["resources"].redis.connection_pool.connection_kwargs
    assert kwargs["socket_timeout"] and kwargs["socket_connect_timeout"]


def test_the_openapi_schema_names_operations_and_documents_errors(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    ops = {(m, p): op for p, item in schema["paths"].items() for m, op in item.items()}
    assert {op["operationId"] for op in ops.values()} == {
        "health-check", "demo-list_cases", "benchmarks-summary", "investigations-create", "investigations-list_mine",
        "investigations-read", "investigations-report", "investigations-events", "investigations-cancel",
    }  # fmt: skip
    create = ops[("post", "/api/v1/investigations")]["responses"]
    assert set(create) == {"200", "202", "422", "429", "503"}
    error = {"$ref": "#/components/schemas/ErrorOut"}
    assert create["422"]["content"]["application/json"]["schema"] == error  # our shape, not FastAPI's default
    assert set(ops[("get", "/api/v1/demo-cases")]["responses"]) == {"200"}
    assert set(ops[("get", "/api/v1/investigations/{run_id}/report")]["responses"]) == {"200", "404", "409", "422"}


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


COUNTERS = {"cycles": 0, "tool_calls": 0, "sec_requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": "0"}


def sample_report(run_id: str) -> dict[str, Any]:
    """A complete report of a run the agent flipped to confirmed, in the shape `agent.graph.build_report` writes."""
    ev = "0000000002-25-000001:main.htm#block=3;char=0"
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
        "comparison": {
            "status": "candidate_discrepancy",
            "reason": "values differ",
            "original": {
                "value": "-267236",
                "concept": "NetIncomeLoss",
                "accession": "0000000002-24-000001",
                "form": "10-K",
                "filed": "2024-03-01",
            },
            "revised": {
                "value": "-1176568",
                "concept": "NetIncomeLoss",
                "accession": "0000000002-25-000001",
                "form": "10-K/A",
                "filed": "2025-02-01",
            },
            "delta": "-909332",
            "pair_label": "independent",
        },
        "confirming_evidence_ids": [ev],
        "limitations": [],
        "stop_reason": "evidence_sufficient",
        "stop_detail": "decide: insufficient_evidence -> confirmed_correction",
        "cause": {
            "label": "unknown",
            "summary": None,
            "claims": [],
            "removed_claims": [],
            "missing_evidence": [],
            "model_limitations": [],
            "note": None,
        },
        "evidence": [
            {
                "evidence_id": ev,
                "accession": "0000000002-25-000001",
                "url": "https://www.sec.gov/Archives/edgar/data/2/000000000225000001/main.htm",
                "filed": "2025-02-01",
                "section": "table",
                "locator": "main.htm#block=3;char=0",
                "text": "As previously reported (267,236) As restated (1,176,568)",
                "sha256": "0" * 64,
            }
        ],
        "agent": {
            **COUNTERS,
            "cycles": 1,
            "tool_calls": 1,
            "cost_usd": "0.011",
            "prices_known": True,
            "model_calls_made": True,
            "findings": [{"evidence_id": ev, "cycle": 1, "tool": "get_evidence"}],
            "tool_log": [
                {
                    "cycle": 1,
                    "tool": "get_evidence",
                    "args": {"blocks": [{"accession": "0000000002-25-000001", "block": 3}]},
                    "ok": True,
                    "error": None,
                }
            ],
        },
        "versions": {"graph": "spec-003-v1", "prompt": "agent-v4", "model": "m", "model_label": "live"},
        "duration_s": 41.2,
        "resumed": False,
    }


# --- events (SSE) and cancel (phase 6) --------------------------------------------------------------------------------


def _add_events(sessions: sessionmaker[Session], run_id: str, nodes: list[str], start: int = 0) -> None:
    with sessions() as s:
        s.add_all(
            RunEvent(investigation_id=uuid.UUID(run_id), seq=i, node=node, summary={"n": i}, counters=COUNTERS)
            for i, node in enumerate(nodes, start)
        )
        s.commit()


def _read_sse(c: TestClient, run_id: str, **headers: str) -> list[dict[str, Any]]:
    """Every SSE frame until the server closes the stream, as {field: value} dicts (comments dropped)."""
    frames: list[dict[str, Any]] = []
    cur: dict[str, Any] = {}
    with c.stream("GET", f"/api/v1/investigations/{run_id}/events", headers=headers) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if not line:
                if cur:
                    frames.append(cur)
                cur = {}
            elif not line.startswith(":"):
                k, _, v = line.partition(": ")
                cur[k] = v
    return [f for f in frames if "event" in f]


@pytest.fixture
def fast_sse(settings: Settings) -> Settings:
    return settings.model_copy(update={"sse_poll_interval_s": 0.05, "sse_max_duration_s": 10.0})


def test_a_finished_run_streams_every_event_then_the_end_and_closes(
    fast_sse: Settings, queue: Queue, sessions: sessionmaker[Session]
) -> None:
    with TestClient(create_app(fast_sse, enqueue=queue)) as c:
        rid = _post(c).json()["id"]
        _add_events(sessions, rid, ["baseline", "route", "final_gate", "persist"])
        _set_run(sessions, rid, execution_status="completed", result_status="no_correction_found")
        frames = _read_sse(c, rid)
    assert [(f["event"], f.get("id")) for f in frames] == [
        ("step", "0"), ("step", "1"), ("step", "2"), ("step", "3"), ("end", None),
    ]  # fmt: skip
    assert json.loads(frames[1]["data"])["node"] == "route"
    end = json.loads(frames[-1]["data"])
    assert (end["execution_status"], end["result_status"]) == ("completed", "no_correction_found")


def test_last_event_id_resumes_after_that_event(
    fast_sse: Settings, queue: Queue, sessions: sessionmaker[Session]
) -> None:
    with TestClient(create_app(fast_sse, enqueue=queue)) as c:
        rid = _post(c).json()["id"]
        _add_events(sessions, rid, ["baseline", "route", "final_gate", "persist"])
        _set_run(sessions, rid, execution_status="failed")
        frames = _read_sse(c, rid, **{"Last-Event-ID": "1"})
    assert [f.get("id") for f in frames] == ["2", "3", None]


def test_a_live_run_delivers_events_written_after_the_stream_opened(
    fast_sse: Settings, queue: Queue, sessions: sessionmaker[Session]
) -> None:
    import threading

    with TestClient(create_app(fast_sse, enqueue=queue)) as c:
        rid = _post(c).json()["id"]
        _set_run(sessions, rid, execution_status="running")

        def worker() -> None:
            time.sleep(0.3)
            _add_events(sessions, rid, ["baseline", "route"])
            time.sleep(0.3)
            _add_events(sessions, rid, ["final_gate", "persist"], start=2)
            _set_run(sessions, rid, execution_status="completed", result_status="no_correction_found")

        t = threading.Thread(target=worker)
        t.start()
        frames = _read_sse(c, rid)
        t.join()
    assert [f["event"] for f in frames] == ["step"] * 4 + ["end"]


def test_events_of_an_unknown_run_are_404(client: TestClient) -> None:
    r = client.get(f"/api/v1/investigations/{uuid.uuid4()}/events")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_cancel_of_a_queued_run_cancels_it_at_once(client: TestClient) -> None:
    rid = _post(client).json()["id"]
    r = client.post(f"/api/v1/investigations/{rid}/cancel")
    assert r.status_code == 202
    assert (r.json()["execution_status"], r.json()["cancel_requested"]) == ("cancelled", True)


def test_cancel_of_a_running_run_only_raises_the_flag(
    client: TestClient, settings: Settings, sessions: sessionmaker[Session]
) -> None:
    rid = _post(client).json()["id"]
    _set_run(sessions, rid, execution_status="running")
    r = client.post(f"/api/v1/investigations/{rid}/cancel")
    assert r.status_code == 202
    assert (r.json()["execution_status"], r.json()["cancel_requested"]) == ("running", True)


def test_cancel_of_a_finished_run_or_a_replay_is_409(
    client: TestClient, settings: Settings, sessions: sessionmaker[Session]
) -> None:
    done = _post(client).json()["id"]
    _set_run(sessions, done, execution_status="completed")
    replay = _post(client).json()["id"]
    _set_run(sessions, replay, is_replay=True)
    for rid in (done, replay):
        r = client.post(f"/api/v1/investigations/{rid}/cancel")
        assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"
    assert client.post(f"/api/v1/investigations/{uuid.uuid4()}/cancel").status_code == 404


def test_cookie_secure_marks_the_session_cookie_secure(settings: Settings, queue: Queue) -> None:
    app = create_app(settings.model_copy(update={"cookie_secure": True}), enqueue=queue)
    with TestClient(app, base_url="https://testserver") as c:
        assert "; secure" in _post(c).headers["set-cookie"].lower()
