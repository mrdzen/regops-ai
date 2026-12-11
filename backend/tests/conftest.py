"""Shared fixtures. PostgreSQL-backed tests need DATABASE_URL (see docker-compose.yml and .env.example)."""

from __future__ import annotations

import os
import socket
import uuid
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver

from app import config
from app.config import ROOT

# `.env` is loaded once into the process environment, and settings read only that environment, so `monkeypatch`
# controls every value a test sees (a value in `.env` cannot leak past `monkeypatch.delenv`).
load_dotenv(ROOT / ".env")
config.ENV_FILE = None


START_DB = "start it with `docker compose up -d --wait postgres`"


def database_url() -> str:
    """DATABASE_URL, or fail: the PostgreSQL tests always run, locally (Docker) and in CI, and never turn into skips."""
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        pytest.fail(f"DATABASE_URL is not set (see .env.example); {START_DB}")
    return url


@pytest.fixture(scope="session")
def pg_checkpointer() -> Iterator[PostgresSaver]:
    """A LangGraph PostgresSaver with its tables set up. Tests use unique thread ids, so no cleanup is needed."""
    url = database_url()
    try:
        psycopg.connect(url, connect_timeout=5).close()
    except psycopg.OperationalError as e:
        pytest.fail(f"PostgreSQL is not reachable ({str(e).strip()[:200]}); {START_DB}")
    with PostgresSaver.from_conn_string(url) as saver:
        saver.setup()
        yield saver


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any socket connection or DNS lookup fails the test: offline code must never reach the network."""

    def guard(*a: object, **k: object) -> None:
        raise AssertionError("network access attempted in offline mode")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "create_connection", guard)
    monkeypatch.setattr(socket, "getaddrinfo", guard)


@pytest.fixture(scope="session")
def api_database_url() -> Iterator[str]:
    """A fresh, empty database on the same server for the API tables, dropped after the session; the tests migrate
    it themselves."""
    from sqlalchemy.engine import make_url

    base = database_url()
    name = f"regops_test_{uuid.uuid4().hex[:10]}"
    try:
        admin = psycopg.connect(base, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as e:
        pytest.fail(f"PostgreSQL is not reachable ({str(e).strip()[:200]}); {START_DB}")
    with admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    try:
        yield make_url(base).set(database=name).render_as_string(hide_password=False)
    finally:
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


BACKEND = ROOT / "backend"
START_REDIS = "start it with `docker compose up -d --wait redis`"


def alembic_config(url: str) -> Any:
    """An Alembic config for `url`, without Alembic reconfiguring the test session's logging."""
    from alembic.config import Config

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session")
def migrated_database_url(api_database_url: str) -> str:
    from alembic import command

    command.upgrade(alembic_config(api_database_url), "head")
    return api_database_url


@pytest.fixture(scope="session")
def migrated_engine(migrated_database_url: str) -> Iterator[Any]:
    from app.db.session import make_engine

    eng = make_engine(migrated_database_url)
    yield eng
    eng.dispose()


@pytest.fixture
def sessions(migrated_engine: Any) -> Any:
    """A session factory on the migrated scratch database (`sessionmaker[Session]`)."""
    from app.db.session import make_sessionmaker

    return make_sessionmaker(migrated_engine)


def redis_url() -> str:
    """REDIS_URL, or fail: the Redis tests always run, locally (Docker) and in CI, and never turn into skips."""
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        pytest.fail(f"REDIS_URL is not set (see .env.example); {START_REDIS}")
    from redis import Redis
    from redis.exceptions import RedisError

    try:
        Redis.from_url(url, socket_connect_timeout=5).ping()
    except RedisError as e:
        pytest.fail(f"Redis is not reachable ({str(e)[:200]}); {START_REDIS}")
    return url


@pytest.fixture
def redis_prefix() -> Iterator[str]:
    """A key prefix of its own for one test; its keys are deleted afterwards."""
    from redis import Redis

    url = redis_url()
    prefix = f"regops-test-{uuid.uuid4().hex[:10]}"
    yield prefix
    r = Redis.from_url(url)
    keys = list(r.scan_iter(f"{prefix}:*"))
    if keys:
        r.delete(*keys)
    r.close()


def regops(*args: str) -> Any:
    """Run the `regops` command in-process (Typer's test runner); the result has `exit_code`, `stdout`, `stderr`."""
    from typer.testing import CliRunner

    from app.commands import cli

    return CliRunner().invoke(cli, list(args))
