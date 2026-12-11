"""SPEC-005 phase 3: the API tables, their Alembic migration and the investigation repository (PostgreSQL)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

from app.db.repository import InvestigationRepository
from app.db.session import make_engine, make_sessionmaker, sqlalchemy_url

BACKEND = Path(__file__).resolve().parents[1]
INPUTS = {"case_id": "P02", "cik": "0000000002", "as_of": "2025-05-01"}


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="module")
def engine(api_database_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config(api_database_url), "head")
    eng = make_engine(api_database_url)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with make_sessionmaker(engine)() as s:
        yield s
        s.rollback()


def test_sqlalchemy_url_uses_psycopg3() -> None:
    assert sqlalchemy_url("postgresql://u:p@h:1/d") == "postgresql+psycopg://u:p@h:1/d"
    assert sqlalchemy_url("postgresql+psycopg://u:p@h:1/d") == "postgresql+psycopg://u:p@h:1/d"
    with pytest.raises(ValueError):
        sqlalchemy_url("mysql://u:p@h/d")


def test_migration_creates_only_the_api_tables_and_matches_the_models(engine: Engine, api_database_url: str) -> None:
    tables = set(inspect(engine).get_table_names())
    assert {"investigations", "run_events", "alembic_version"} <= tables
    command.check(alembic_config(api_database_url))  # raises when the models and the migrations disagree


def test_migration_downgrades_and_upgrades_again(api_database_url: str, engine: Engine) -> None:
    cfg = alembic_config(api_database_url)
    command.downgrade(cfg, "base")
    assert "investigations" not in inspect(engine).get_table_names()
    command.upgrade(cfg, "head")
    assert "investigations" in inspect(engine).get_table_names()


def test_checkpoint_tables_are_left_alone(api_database_url: str, engine: Engine) -> None:
    """A LangGraph checkpoint table in the same database is neither reported as drift nor dropped."""
    with engine.begin() as c:
        c.execute(text("CREATE TABLE IF NOT EXISTS checkpoints (thread_id text)"))
    command.check(alembic_config(api_database_url))
    assert "checkpoints" in inspect(engine).get_table_names()


def test_create_queues_a_run_with_defaults(session: Session) -> None:
    run, created = InvestigationRepository(session).create(case_id="P02", inputs=INPUTS, visitor_id="v1")
    assert created
    assert (run.execution_status, run.attempts, run.cancel_requested, run.is_replay) == ("queued", 0, False, False)
    assert run.report is None and run.result_status is None
    assert run.created_at is not None


def test_the_same_idempotency_key_returns_the_first_run(session: Session) -> None:
    repo = InvestigationRepository(session)
    first, created = repo.create(case_id="P02", inputs=INPUTS, visitor_id="v2", idempotency_key="k1")
    again, created_again = repo.create(case_id="P02", inputs=INPUTS, visitor_id="v2", idempotency_key="k1")
    assert created and not created_again
    assert again.id == first.id
    other, created_other = repo.create(case_id="P02", inputs=INPUTS, visitor_id="v3", idempotency_key="k1")
    assert created_other and other.id != first.id  # a key is scoped to its visitor


def test_runs_without_a_key_are_never_merged(session: Session) -> None:
    repo = InvestigationRepository(session)
    a, _ = repo.create(case_id="P02", inputs=INPUTS, visitor_id="v4")
    b, _ = repo.create(case_id="P02", inputs=INPUTS, visitor_id="v4")
    assert a.id != b.id


def test_list_for_visitor_is_newest_first_and_own_only(session: Session) -> None:
    repo = InvestigationRepository(session)
    ids = [repo.create(case_id=c, inputs=INPUTS, visitor_id="v5")[0].id for c in ("P01", "P02", "P03")]
    repo.create(case_id="P02", inputs=INPUTS, visitor_id="someone-else")
    assert [r.id for r in repo.list_for_visitor("v5")] == ids[::-1]


def test_get_returns_none_for_an_unknown_id(session: Session) -> None:
    assert InvestigationRepository(session).get(uuid.uuid4()) is None


def test_an_unknown_execution_status_is_refused(session: Session) -> None:
    from sqlalchemy.exc import IntegrityError

    run, _ = InvestigationRepository(session).create(case_id="P02", inputs=INPUTS, visitor_id="v6")
    run.execution_status = "partial"
    with pytest.raises(IntegrityError):
        session.flush()


def test_deleting_a_run_deletes_its_events(session: Session) -> None:
    from app.db.models import RunEvent

    run, _ = InvestigationRepository(session).create(case_id="P02", inputs=INPUTS, visitor_id="v7")
    session.add(RunEvent(investigation_id=run.id, seq=1, node="baseline", summary={}, counters={}))
    session.flush()
    session.execute(text("DELETE FROM investigations WHERE id = :id"), {"id": run.id})
    assert (
        session.execute(text("SELECT count(*) FROM run_events WHERE investigation_id = :id"), {"id": run.id}).scalar()
        == 0
    )
