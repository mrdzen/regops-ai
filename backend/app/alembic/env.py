"""Alembic environment (SPEC-005). Autogenerate and `alembic check` cover only the API tables in `app.db.models`. The
LangGraph checkpoint tables are created by revision `c6d8cd65aa1e` through `PostgresSaver.setup()`, which versions
their schema itself, so they are never compared here.

The URL is `sqlalchemy.url` when a caller sets it (the tests do), else `DATABASE_URL` from the settings."""

from __future__ import annotations

from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy import create_engine

from app.db.models import Base
from app.db.session import make_engine, sqlalchemy_url

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def include_name(name: str | None, type_: str, parent_names: Any) -> bool:
    """Only tables this metadata declares: the checkpoint tables have their schema from the library."""
    if type_ == "table":
        return name in target_metadata.tables
    return True


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url")
    engine = create_engine(sqlalchemy_url(url)) if url else make_engine()
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, include_name=include_name, compare_type=True
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise SystemExit("offline (SQL script) migrations are not used; run against a database")
run_migrations_online()
