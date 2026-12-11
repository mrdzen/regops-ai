"""SPEC-005 phase 7.1: exporting a finished run and seeding it back as a replay (PostgreSQL)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Investigation, RunEvent
from app.db.repository import InvestigationRepository
from app.db.session import make_engine, make_sessionmaker
from app.services.demo import NotExportable, export_run, seed
from tests.test_api import CASES, Queue, make_settings, sample_report


@pytest.fixture(scope="module")
def engine(migrated_database_url: str) -> Iterator[Engine]:
    eng = make_engine(migrated_database_url)
    yield eng
    eng.dispose()


@pytest.fixture
def sessions(engine: Engine) -> sessionmaker[Session]:
    return make_sessionmaker(engine)


def finished_run(sessions: sessionmaker[Session], status: str = "completed") -> uuid.UUID:
    with sessions() as s:
        run, _ = InvestigationRepository(s).create(
            case_id="P02", inputs=CASES["P02"], visitor_id="someone", idempotency_key=uuid.uuid4().hex
        )
        rep = sample_report(str(run.id))
        run.execution_status, run.attempts = status, 1
        run.report, run.result_status = rep, rep["status"]
        run.cost_usd, run.model_label = Decimal("0.011000"), "live"
        for i, node in enumerate(["baseline", "route", "final_gate", "persist"]):
            s.add(RunEvent(investigation_id=run.id, seq=i, node=node, summary={"i": i}, counters={"tool_calls": i}))
        s.commit()
        return run.id


def test_export_then_seed_gives_a_replay_with_the_same_id_report_and_events(
    tmp_path: Path, sessions: sessionmaker[Session]
) -> None:
    rid = finished_run(sessions)
    with sessions() as s:
        path = export_run(s, rid, tmp_path)
    doc = json.loads(path.read_text())
    assert path.name == "P02.json"
    assert "visitor_id" not in doc["run"] and "idempotency_key" not in doc["run"]
    assert [e["node"] for e in doc["events"]] == ["baseline", "route", "final_gate", "persist"]

    with sessions() as s:  # the recording database is not the demo one: drop the live run first
        s.delete(s.get_one(Investigation, rid))
        s.commit()
    for _ in range(2):  # seeding is idempotent
        with sessions() as s:
            assert seed(s, tmp_path) == [rid]
    with sessions() as s:
        run = s.get_one(Investigation, rid)
        assert (run.is_replay, run.visitor_id, run.execution_status) == (True, "replay", "completed")
        assert run.report == doc["run"]["report"] and run.cost_usd == Decimal("0.011000")
        n = s.execute(select(func.count()).select_from(RunEvent).where(RunEvent.investigation_id == rid)).scalar_one()
        assert n == 4


def test_only_a_completed_run_is_exported(tmp_path: Path, sessions: sessionmaker[Session]) -> None:
    rid = finished_run(sessions, status="failed")
    with sessions() as s, pytest.raises(NotExportable, match="failed"):
        export_run(s, rid, tmp_path)
    with sessions() as s, pytest.raises(NotExportable, match="no investigation"):
        export_run(s, uuid.uuid4(), tmp_path)


def test_a_seeded_replay_reads_through_the_same_routes(
    tmp_path: Path, sessions: sessionmaker[Session], migrated_database_url: str, redis_prefix: str
) -> None:
    settings = make_settings(tmp_path / "api", migrated_database_url, redis_prefix)
    exports = tmp_path / "runs"
    from app.api.main import create_app

    rid = finished_run(sessions)
    with sessions() as s:
        export_run(s, rid, exports)
        s.delete(s.get_one(Investigation, rid))
        s.commit()
    with sessions() as s:
        seed(s, exports)
    with TestClient(create_app(settings, enqueue=Queue())) as c:
        run = c.get(f"/api/v1/investigations/{rid}").json()
        assert (run["is_replay"], run["result_status"]) == (True, "confirmed_correction")
        assert c.get(f"/api/v1/investigations/{rid}/report").json()["status"] == "confirmed_correction"
        assert c.post(f"/api/v1/investigations/{rid}/cancel").status_code == 409
        assert c.get("/api/v1/investigations").json()["items"] == []  # a replay belongs to no visitor
