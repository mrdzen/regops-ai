"""The worker's task: run one investigation live (SPEC-005 phase 5).

`run_investigation` builds the worker once per process (`make_worker`; tests replace it) and calls
`services.runs.execute`. `live_run` is the production run: live SEC through `SecClient` (cache first), the live model,
the per-run limits of the agent, a PostgreSQL checkpointer keyed by the run id (its tables come from the Alembic
migrations) and output under `worker_data_dir`.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver

from ..agent.budget import Limits, Prices
from ..agent.graph import OnStep, Runtime, run_agent
from ..config import get_settings
from ..db.session import make_engine, make_sessionmaker
from ..pipeline.chat_model import make_chat_model
from ..pipeline.models import Case, fetch_case_id
from ..pipeline.sec_client import SecClient
from ..services.runs import Worker, execute
from .celery_app import TASK, celery_app


def live_run(case: Case, run_id: str, on_step: OnStep) -> dict[str, Any]:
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
    with PostgresSaver.from_conn_string(s.database_url) as saver:  # tables from `alembic upgrade head`
        return run_agent(case, rt, run_id=run_id, checkpointer=saver, on_step=on_step)


def _production_worker() -> Worker:
    s = get_settings()
    return Worker(
        sessions=make_sessionmaker(make_engine(s.database_url)), run=live_run, max_attempts=s.worker_max_attempts
    )


make_worker: Callable[[], Worker] = _production_worker
_worker: Worker | None = None


@celery_app.task(name=TASK)
def run_investigation(run_id: str) -> str | None:
    global _worker
    if _worker is None:
        _worker = make_worker()
    return execute(uuid.UUID(run_id), _worker)
