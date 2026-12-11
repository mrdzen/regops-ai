"""Engine and session factory (SPEC-005 phase 3). Sessions are synchronous: the agent and the worker are synchronous,
and FastAPI runs synchronous handlers in its thread pool."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from ..config import get_settings

# Seconds to wait for a new database connection before failing, unless DATABASE_URL sets `connect_timeout` itself.
CONNECT_TIMEOUT_S = 5


def sqlalchemy_url(url: str) -> str:
    """`DATABASE_URL` as SQLAlchemy needs it: the psycopg 3 driver, not SQLAlchemy's default psycopg2, and a connect
    timeout, so an unreachable database fails a request instead of hanging it."""
    u = make_url(url)
    if u.drivername not in ("postgresql", "postgres", "postgresql+psycopg"):
        raise ValueError("DATABASE_URL must be a postgresql:// URL")
    query = {"connect_timeout": str(CONNECT_TIMEOUT_S), **u.query}
    return u.set(drivername="postgresql+psycopg", query=query).render_as_string(hide_password=False)


def make_engine(url: str | None = None) -> Engine:
    raw = (url or get_settings().database_url).strip()
    if not raw:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return create_engine(sqlalchemy_url(raw), pool_pre_ping=True)


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
