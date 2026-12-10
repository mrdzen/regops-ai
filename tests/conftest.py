"""Shared fixtures. PostgreSQL-backed tests need DATABASE_URL (see docker-compose.yml and .env.example)."""

from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def database_url_or_skip() -> str:
    """DATABASE_URL, or skip with a reason locally. In CI a missing database fails instead of skipping, so the
    PostgreSQL tests cannot silently stop running there."""
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    msg = "DATABASE_URL is not set; start PostgreSQL with `docker compose up -d postgres`"
    if os.getenv("CI"):
        pytest.fail(msg)
    pytest.skip(msg)


@pytest.fixture(scope="session")
def pg_checkpointer() -> Iterator[PostgresSaver]:
    """A LangGraph PostgresSaver with its tables set up. Tests use unique thread ids, so no cleanup is needed."""
    with PostgresSaver.from_conn_string(database_url_or_skip()) as saver:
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
