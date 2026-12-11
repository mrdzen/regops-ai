"""The worker's task: run one investigation live (SPEC-005 phase 5).

`run_investigation` builds the worker once per process on its first task (`make_worker`; tests replace it) and calls
`services.runs.execute`. In production the worker holds `WorkerResources` (engine, sessions, a pooled checkpointer)
and runs `LiveRun`; the shutdown signals close the resources (SPEC-011).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from celery.signals import worker_process_shutdown, worker_shutdown
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from ..agent.budget import Limits, Prices
from ..agent.graph import OnStep, Runtime, run_agent
from ..config import get_settings
from ..db.session import make_engine, make_sessionmaker
from ..pipeline.chat_model import make_chat_model
from ..pipeline.models import Case, fetch_case_id
from ..pipeline.sec_client import SecClient
from ..services.runs import Worker, execute
from .celery_app import TASK, celery_app


class WorkerResources:
    """What one worker process holds for its runs: the engine and session factory for the API tables, and one
    checkpointer on a small connection pool (`check` replaces a connection the database dropped). Built on the first
    task of a process, closed by the shutdown signals below."""

    def __init__(self, database_url: str) -> None:
        self.engine = make_engine(database_url)
        self.sessions = make_sessionmaker(self.engine)
        self.pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
            database_url,
            min_size=1,
            max_size=2,
            connection_class=Connection[DictRow],
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
            check=ConnectionPool.check_connection,
            open=True,
        )
        self.checkpointer = PostgresSaver(self.pool)  # tables from `alembic upgrade head`

    def close(self) -> None:
        if not self.pool.closed:
            self.pool.close()
        self.engine.dispose()


@dataclass(frozen=True)
class LiveRun:
    """The production run: live SEC (cache first), the live model, the agent's per-run limits, output under
    `worker_data_dir`, checkpoints keyed by the run id."""

    checkpointer: PostgresSaver

    def __call__(self, case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
        s = get_settings()
        limits = Limits()
        client = SecClient(
            offline=False, case_id=fetch_case_id(case), run_case=case["case_id"], results_dir=s.worker_data_dir / "sec"
        )
        rt = Runtime(
            client=client,
            model=make_chat_model(limits.max_output_tokens),
            mode="live",
            out_dir=s.worker_data_dir / "reports",
            limits=limits,
            prices=Prices.from_env(),
            model_label="live",
        )
        return run_agent(case, rt, run_id=run_id, checkpointer=self.checkpointer, on_step=on_step)


_resources: WorkerResources | None = None


def _production_worker() -> Worker:
    global _resources
    s = get_settings()
    _resources = WorkerResources(s.database_url)
    return Worker(
        sessions=_resources.sessions, run=LiveRun(_resources.checkpointer), max_attempts=s.worker_max_attempts
    )


make_worker: Callable[[], Worker] = _production_worker
_worker: Worker | None = None


@celery_app.task(name=TASK)
def run_investigation(run_id: str) -> str | None:
    global _worker
    if _worker is None:
        _worker = make_worker()
    return execute(uuid.UUID(run_id), _worker)


def close_resources(**_: Any) -> None:
    """Close this process's resources, if it built any (a prefork child on `worker_process_shutdown`, the solo pool's
    process on `worker_shutdown`)."""
    global _worker, _resources
    if _resources is not None:
        _resources.close()
        _resources = None
    _worker = None


worker_process_shutdown.connect(close_resources, weak=False)
worker_shutdown.connect(close_resources, weak=False)
