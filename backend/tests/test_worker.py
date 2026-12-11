"""SPEC-005 phase 5: executing a queued run (`services.runs.execute`) and the Celery task, on PostgreSQL and Redis.
The agent runs with a scripted model and synthetic baselines; no SEC or model provider is called."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.agent.events import OnStep, Step, summarize
from app.agent.fake import stop_immediately
from app.agent.graph import run_agent
from app.api.schemas import RunEventOut
from app.db.models import Investigation, RunEvent
from app.db.repository import InvestigationRepository
from app.pipeline.models import CASE as CASE_ADAPTER
from app.pipeline.models import Case
from app.services.runs import Worker, execute
from tests.test_agent_graph import CASE, discrepancy, fake_baseline, runtime, unchanged
from tests.test_agent_stream import flipping_runtime

# No `no_network` guard here: it would also block the PostgreSQL and Redis connections these tests need. SEC is
# never reached: the agent runs on the synthetic documents and fake client of `tests.test_agent_graph`.


class WorkerDied(BaseException):
    """Stands for the worker process dying mid-run: not an `Exception`, so `execute` cannot catch it."""


def new_run(sessions: sessionmaker[Session], **values: Any) -> uuid.UUID:
    with sessions() as s:
        run, _ = InvestigationRepository(s).create(case_id=CASE["case_id"], inputs=dict(CASE), visitor_id="w")
        for k, v in values.items():
            setattr(run, k, v)
        s.commit()
        return run.id


def row(sessions: sessionmaker[Session], run_id: uuid.UUID) -> Investigation:
    with sessions() as s:
        return s.get_one(Investigation, run_id)


def events(sessions: sessionmaker[Session], run_id: uuid.UUID) -> list[RunEvent]:
    with sessions() as s:
        return list(
            s.execute(select(RunEvent).where(RunEvent.investigation_id == run_id).order_by(RunEvent.seq)).scalars()
        )


def agent_run(
    tmp_path: Path, saver: PostgresSaver, status: str = "no_correction_found"
) -> Callable[[Case, str, OnStep], dict[str, Any]]:
    cmp = unchanged() if status == "no_correction_found" else discrepancy()

    def run(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
        rt = runtime(tmp_path / run_id, stop_immediately(), fake_baseline(status, cmp))
        return run_agent(case, rt, run_id=run_id, checkpointer=saver, on_step=on_step)

    return run


def never_called(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
    raise AssertionError("the agent ran")


def test_the_catalog_case_validates() -> None:
    assert CASE_ADAPTER.validate_python(dict(CASE)) == CASE


def test_a_completed_run_stores_the_report_status_cost_and_one_event_per_node(
    tmp_path: Path, sessions: sessionmaker[Session], pg_checkpointer: PostgresSaver
) -> None:
    rid = new_run(sessions)
    assert execute(rid, Worker(sessions, agent_run(tmp_path, pg_checkpointer))) == "completed"
    r = row(sessions, rid)
    assert (r.execution_status, r.result_status, r.attempts, r.error) == ("completed", "no_correction_found", 1, None)
    assert r.report is not None and r.report["run_id"] == str(rid) and r.report["status"] == r.result_status
    assert r.cost_usd == Decimal(r.report["agent"]["cost_usd"]) and r.model_label == "fake"
    assert r.started_at is not None and r.finished_at is not None
    ev = events(sessions, rid)
    assert [e.node for e in ev] == ["baseline", "route", "final_gate", "persist"]
    assert [e.seq for e in ev] == sorted({e.seq for e in ev})
    assert ev[0].summary["baseline_status"] == "no_correction_found"
    assert ev[1].summary["routing"] == "deterministic"
    assert ev[-1].summary["status"] == "no_correction_found"


def test_an_agent_run_reports_tools_and_the_status_flip(
    tmp_path: Path, sessions: sessionmaker[Session], pg_checkpointer: PostgresSaver
) -> None:
    def run(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
        return run_agent(case, flipping_runtime(tmp_path), run_id=run_id, checkpointer=pg_checkpointer, on_step=on_step)

    rid = new_run(sessions)
    assert execute(rid, Worker(sessions, run)) == "completed"
    assert row(sessions, rid).result_status == "confirmed_correction"
    ev = {e.node: e for e in events(sessions, rid)}  # the last event of each node
    assert ev["plan"].summary == {"requested_tools": ["get_evidence"]}
    assert [t["tool"] for t in ev["act"].summary["tools"]] == ["get_evidence"]
    assert ev["act"].summary["new_evidence_ids"]
    assert ev["verify"].summary["status"] == "confirmed_correction"
    assert ev["verify"].summary["stop_reason"] == "evidence_sufficient"
    assert ev["persist"].counters["tool_calls"] == 2
    assert "started_at" not in ev["persist"].counters  # an internal clock reading, not progress
    for e in events(sessions, rid):  # every stored step is one the events stream can send
        RunEventOut.model_validate(e)


def test_event_summaries_never_copy_model_text() -> None:
    from langchain_core.messages import AIMessage

    secret = "MODEL WROTE THIS"
    plan = summarize("plan", {"messages": [AIMessage(content=secret, tool_calls=[])]})
    report = summarize("report", {"draft": {"cause_summary": secret}})
    gate = summarize("final_gate", {"cause": {"label": "quoted", "summary": secret, "claims": [{"text": secret}]}})
    assert secret not in json.dumps([plan, report, gate])
    assert gate == {"cause_label": "quoted", "claims_kept": 1}


def test_a_failing_run_is_failed_with_no_result(
    sessions: sessionmaker[Session], pg_checkpointer: PostgresSaver
) -> None:
    def broken(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
        raise RuntimeError("SEC answered 503")

    rid = new_run(sessions)
    assert execute(rid, Worker(sessions, broken)) == "failed"
    r = row(sessions, rid)
    assert (r.result_status, r.report) == (None, None)
    assert r.error == "RuntimeError: SEC answered 503"


def test_a_run_cancelled_before_it_starts_never_runs(sessions: sessionmaker[Session]) -> None:
    rid = new_run(sessions, cancel_requested=True)
    assert execute(rid, Worker(sessions, never_called)) == "cancelled"
    assert row(sessions, rid).attempts == 0


def test_a_run_cancelled_while_running_stops_after_the_current_node(
    tmp_path: Path, sessions: sessionmaker[Session], pg_checkpointer: PostgresSaver
) -> None:
    inner = agent_run(tmp_path, pg_checkpointer, "insufficient_evidence")

    def run(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
        def step(st: Step) -> bool:
            if st.node == "route":  # the visitor presses cancel while route runs
                with sessions() as s:
                    s.execute(
                        update(Investigation).where(Investigation.id == uuid.UUID(run_id)).values(cancel_requested=True)
                    )
                    s.commit()
            return on_step(st)

        return inner(case, run_id, step)

    rid = new_run(sessions)
    assert execute(rid, Worker(sessions, run)) == "cancelled"
    assert [e.node for e in events(sessions, rid)] == ["baseline", "route"]
    assert row(sessions, rid).result_status is None


def test_a_run_past_its_attempts_is_failed_without_running(sessions: sessionmaker[Session]) -> None:
    rid = new_run(sessions, attempts=3, execution_status="running")
    assert execute(rid, Worker(sessions, never_called, max_attempts=3)) == "failed"
    assert row(sessions, rid).error == "gave up after 3 attempts"


def test_a_redelivered_finished_run_is_left_alone(sessions: sessionmaker[Session]) -> None:
    rid = new_run(sessions, execution_status="completed")
    assert execute(rid, Worker(sessions, never_called)) == "completed"


def test_a_run_whose_worker_died_resumes_without_duplicate_events(
    tmp_path: Path, sessions: sessionmaker[Session], pg_checkpointer: PostgresSaver
) -> None:
    inner = agent_run(tmp_path, pg_checkpointer)

    def dies_after_route(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
        def step(st: Step) -> bool:
            ok = on_step(st)
            if st.node == "route":
                raise WorkerDied
            return ok

        return inner(case, run_id, step)

    rid = new_run(sessions)
    with pytest.raises(WorkerDied):
        execute(rid, Worker(sessions, dies_after_route))
    assert row(sessions, rid).execution_status == "running"
    assert [e.node for e in events(sessions, rid)] == ["baseline", "route"]

    assert execute(rid, Worker(sessions, inner)) == "completed"  # the redelivery
    ev = events(sessions, rid)
    assert [e.node for e in ev] == ["baseline", "route", "final_gate", "persist"]
    assert len({e.seq for e in ev}) == 4
    r = row(sessions, rid)
    assert r.attempts == 2 and r.report is not None and r.report["resumed"] is True


def test_a_real_celery_worker_runs_a_queued_run_end_to_end(
    tmp_path: Path, sessions: sessionmaker[Session], pg_checkpointer: PostgresSaver, monkeypatch: pytest.MonkeyPatch
) -> None:
    from celery.contrib.testing.worker import start_worker

    from app.worker import tasks
    from app.worker.celery_app import celery_app, enqueue

    monkeypatch.setitem(celery_app.conf, "task_default_queue", f"regops-test-{uuid.uuid4().hex[:8]}")
    monkeypatch.setattr(tasks, "make_worker", lambda: Worker(sessions, agent_run(tmp_path, pg_checkpointer)))
    monkeypatch.setattr(tasks, "_worker", None)
    rid = new_run(sessions)
    with start_worker(celery_app, pool="solo", perform_ping_check=False, shutdown_timeout=30):
        enqueue(rid)
        deadline = time.monotonic() + 30
        while row(sessions, rid).execution_status in ("queued", "running") and time.monotonic() < deadline:
            time.sleep(0.2)
    r = row(sessions, rid)
    assert (r.execution_status, r.result_status) == ("completed", "no_correction_found")
    assert len(events(sessions, rid)) == 4


# --- SPEC-011: worker resources and logging ---------------------------------------------------------------------


def test_worker_resources_checkpoint_through_the_pool_and_close_once(pg_checkpointer: PostgresSaver) -> None:
    """The pooled checkpointer works on the migrated tables (the session fixture set them up) and `close()` can run
    twice (a prefork child and a solo pool may both signal)."""
    from langgraph.checkpoint.base import empty_checkpoint

    from app.worker.tasks import WorkerResources

    from .conftest import database_url

    res = WorkerResources(database_url())
    try:
        config: Any = {"configurable": {"thread_id": f"w-{uuid.uuid4().hex}", "checkpoint_ns": ""}}
        saved = res.checkpointer.put(config, empty_checkpoint(), {"source": "input", "step": -1}, {})
        assert res.checkpointer.get_tuple(saved) is not None
    finally:
        res.close()
    assert res.pool.closed
    res.close()


def test_the_shutdown_signal_closes_what_the_process_built(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.worker import tasks

    closed: list[bool] = []

    class Fake:
        def close(self) -> None:
            closed.append(True)

    monkeypatch.setattr(tasks, "_resources", None)
    tasks.close_resources()  # nothing built: nothing to close
    assert closed == []
    monkeypatch.setattr(tasks, "_resources", Fake())
    monkeypatch.setattr(tasks, "_worker", object())
    tasks.close_resources()
    assert closed == [True]
    assert tasks._resources is None and tasks._worker is None


def test_the_worker_logs_through_app_logs() -> None:
    from celery.signals import setup_logging

    from app.worker.celery_app import configure_logging

    receivers = [ref() for _, ref in setup_logging.receivers]  # weak references
    assert configure_logging in receivers
