"""Engine and session factory (SPEC-005 phase 3). Sessions are synchronous: the agent and the worker are synchronous,
and FastAPI runs synchronous handlers in its thread pool."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import get_settings


def sqlalchemy_url(url: str) -> str:
    """`DATABASE_URL` as SQLAlchemy needs it: the psycopg 3 driver, not SQLAlchemy's default psycopg2."""
    for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    raise ValueError("DATABASE_URL must be a postgresql:// URL")


def make_engine(url: str | None = None) -> Engine:
    raw = (url or get_settings().database_url).strip()
    if not raw:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return create_engine(sqlalchemy_url(raw), pool_pre_ping=True)


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
