"""SPEC-005 phase 3: the API tables, the Alembic migrations (with the LangGraph checkpoint tables) and the
investigation repository (PostgreSQL)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

from app.db.repository import InvestigationRepository
from app.db.session import make_engine, make_sessionmaker, sqlalchemy_url
from tests.conftest import alembic_config

CHECKPOINT_TABLES = {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}
INPUTS = {"case_id": "P02", "cik": "0000000002", "as_of": "2025-05-01"}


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


def test_sqlalchemy_url_uses_psycopg3_and_a_connect_timeout() -> None:
    assert sqlalchemy_url("postgresql://u:p@h:1/d") == "postgresql+psycopg://u:p@h:1/d?connect_timeout=5"
    assert sqlalchemy_url("postgresql+psycopg://u:p@h:1/d") == "postgresql+psycopg://u:p@h:1/d?connect_timeout=5"
    # a timeout in DATABASE_URL wins
    assert (
        sqlalchemy_url("postgresql://u:p@h:1/d?connect_timeout=1") == "postgresql+psycopg://u:p@h:1/d?connect_timeout=1"
    )
    with pytest.raises(ValueError):
        sqlalchemy_url("mysql://u:p@h/d")


def test_migration_creates_only_the_api_tables_and_matches_the_models(engine: Engine, api_database_url: str) -> None:
    tables = set(inspect(engine).get_table_names())
    assert {"investigations", "run_events", "alembic_version"} <= tables
    command.check(alembic_config(api_database_url))  # raises when the models and the migrations disagree


def test_migration_downgrades_and_upgrades_again(api_database_url: str, engine: Engine) -> None:
    cfg = alembic_config(api_database_url)
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    command.upgrade(cfg, "head")
    assert {"investigations", *CHECKPOINT_TABLES} <= set(inspect(engine).get_table_names())


def checkpoint_version(engine: Engine) -> int:
    with engine.connect() as c:
        return int(c.execute(text("SELECT max(v) FROM checkpoint_migrations")).scalar_one())


def test_migration_creates_the_checkpoint_tables_at_the_library_version(api_database_url: str, engine: Engine) -> None:
    """The LangGraph checkpoint tables come from `alembic upgrade head`, at the schema version of the installed
    library. A library upgrade that adds a schema step fails here until a new revision calls `setup()` again."""
    assert CHECKPOINT_TABLES <= set(inspect(engine).get_table_names())
    assert checkpoint_version(engine) == len(PostgresSaver.MIGRATIONS) - 1
    command.check(alembic_config(api_database_url))  # the checkpoint tables are not reported as drift


def test_upgrading_again_or_calling_setup_changes_nothing(api_database_url: str, engine: Engine) -> None:
    before = checkpoint_version(engine)
    command.upgrade(alembic_config(api_database_url), "head")
    with PostgresSaver.from_conn_string(api_database_url) as saver:
        saver.setup()
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM checkpoint_migrations")).scalar_one() == before + 1
    assert checkpoint_version(engine) == before


def test_a_checkpointer_works_on_the_migrated_tables(api_database_url: str) -> None:
    """The migrated schema is complete: a checkpoint is written and read back with no `setup()` call."""
    config: RunnableConfig = {"configurable": {"thread_id": f"t-{uuid.uuid4().hex}", "checkpoint_ns": ""}}
    with PostgresSaver.from_conn_string(api_database_url) as saver:
        saved = saver.put(config, empty_checkpoint(), {"source": "input", "step": -1}, {})
        got = saver.get_tuple(saved)
    assert got is not None
    assert got.config["configurable"]["checkpoint_id"] == saved["configurable"]["checkpoint_id"]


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
