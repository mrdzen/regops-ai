"""SPEC-011: one logging configuration for the API and the worker."""

from __future__ import annotations

import logging

import pytest

from app import logs


@pytest.fixture
def restore_logging():
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:], root.level = handlers, level


@pytest.mark.usefixtures("restore_logging")
def test_configure_logs_app_records_at_info_with_time_level_and_logger(capsys: pytest.CaptureFixture[str]) -> None:
    logs.configure("INFO")
    logging.getLogger("app.services.runs").info("run %s started", "r1")
    logging.getLogger("app.services.runs").debug("not shown")
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1
    assert err[0].endswith(" INFO app.services.runs: run r1 started")


@pytest.mark.usefixtures("restore_logging")
def test_configure_takes_celery_numeric_levels_and_quiets_http_clients(capsys: pytest.CaptureFixture[str]) -> None:
    logs.configure(logging.WARNING)
    logging.getLogger("app.x").info("dropped")
    assert capsys.readouterr().err == ""
    assert logs.LOGGING["loggers"]["httpx"]["level"] == "WARNING"
