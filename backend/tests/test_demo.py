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


def test_the_catalog_holds_public_case_inputs_verbatim() -> None:
    """Every catalog case is the same public input as in its cases file (`cases.json` or an eval cases file), so the
    catalog adds no key and no value of its own to what the pipeline sees."""
    from app.config import ROOT, get_settings
    from app.services.catalog import load_catalog

    public: dict[str, dict[str, object]] = {}
    for path in [ROOT / "cases.json", *sorted((ROOT / "benchmarks").glob("eval*/cases_eval*.json"))]:
        raw = json.loads(path.read_text())
        for c in raw if isinstance(raw, list) else raw["cases"]:
            public.setdefault(c["case_id"], c)
    raw_catalog = json.loads(get_settings().catalog_file.read_text())
    catalog = load_catalog(get_settings().catalog_file)
    assert len(catalog) == 6
    for entry in raw_catalog["cases"]:
        assert entry["case"] == public[entry["case"]["case_id"]]
        assert set(entry) == {"title", "description", "case", "replay_run_id"}


def test_every_catalog_case_can_be_started(tmp_path: Path, migrated_database_url: str, redis_prefix: str) -> None:
    from app.api.main import create_app
    from app.config import get_settings

    settings = make_settings(tmp_path, migrated_database_url, redis_prefix).model_copy(
        update={"catalog_file": get_settings().catalog_file, "rate_limit_visitor_per_hour": 100}
    )
    queue = Queue()
    with TestClient(create_app(settings, enqueue=queue)) as c:
        ids = [d["case_id"] for d in c.get("/api/v1/demo-cases").json()["items"]]
        assert ids == ["P01_FILED", "P01_PRE", "P02", "E65", "N01", "N01_TRAP"]
        assert [c.post("/api/v1/investigations", json={"case_id": i}).status_code for i in ids] == [202] * 6
    assert len(queue.sent) == 6


def test_every_catalog_case_has_its_recorded_replay() -> None:
    from app.config import ROOT, get_settings
    from app.services.catalog import load_catalog

    for case_id, entry in load_catalog(get_settings().catalog_file).items():
        doc = json.loads((ROOT / "datasets" / "demo" / "runs" / f"{case_id}.json").read_text())
        assert uuid.UUID(doc["run"]["id"]) == entry.replay_run_id
        assert doc["run"]["inputs"] == dict(entry.case)
        assert doc["run"]["execution_status"] == "completed"
        assert doc["run"]["report"]["status"] == doc["run"]["result_status"]
        assert [e["seq"] for e in doc["events"]] == sorted({e["seq"] for e in doc["events"]})
