"""The Celery application and `enqueue` (SPEC-005, Q2).

Redis is the broker. A run is acknowledged only after it finishes (`acks_late`), and a run whose worker process dies
is put back (`reject_on_worker_lost`); Redis also redelivers an unacknowledged run after `visibility_timeout`. A
redelivered run resumes from its LangGraph checkpoint, so finished nodes are not repeated. One run at a time
(`worker_concurrency=1`, `worker_prefetch_multiplier=1`). Results are not stored in Celery: the database row is the
only record of a run. Logging is `app.logs`, applied from Celery's `setup_logging` signal.

The API sends a run by task name, so it does not import the agent.
"""

from __future__ import annotations

import uuid
from typing import Any

from celery import Celery  # typed by the `celery-types` stubs (dev dependency)
from celery.signals import setup_logging

from .. import logs
from ..config import get_settings

TASK = "regops.run_investigation"


def make_celery() -> Celery:
    s = get_settings()
    app = Celery("regops", broker=s.redis_url or None, include=["app.worker.tasks"])
    app.conf.update(
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_ignore_result=True,
        task_serializer="json",
        accept_content=["json"],
        task_default_queue="regops",
        worker_concurrency=1,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
        broker_transport_options={"visibility_timeout": s.worker_visibility_timeout_s},
    )
    return app


celery_app = make_celery()


@setup_logging.connect
def configure_logging(loglevel: int | str | None = None, **_: Any) -> None:
    """With a receiver on this signal Celery leaves logging to us: the worker logs as the API does (`app.logs`)."""
    logs.configure(loglevel or "INFO")


def enqueue(run_id: uuid.UUID) -> None:
    celery_app.send_task(TASK, args=[str(run_id)])
