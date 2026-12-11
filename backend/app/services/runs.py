"""Executing one queued run in the worker (SPEC-005 phase 5). Celery calls `execute`; everything else is here so it
can be tested without a broker.

- `execute` claims the run under a row lock: a finished run (a redelivery after completion) is left alone, a run with
  `cancel_requested` becomes `cancelled`, a run delivered more than `max_attempts` times becomes `failed`. Otherwise it
  counts the attempt, marks it `running`, and runs the agent through `run` with a step callback.
- The callback records one run event per finished node (`seq` is the checkpoint step; a repeated write after a
  resume is ignored) and stops the run when `cancel_requested` is set.
- A completed run stores the agent report exactly as JSON (money as decimal strings), its status as the result
  status, and its cost. Any exception makes the run `failed` with the error text and no result status: a technical
  failure is never a finding.
- With one worker at concurrency 1 (SPEC-005, Q2) a run is never executed twice at once: a redelivery only happens
  after the worker that held it died, or once it is finished.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from ..agent.events import OnStep, Step, summarize
from ..agent.graph import RunCancelled
from ..db.models import ExecutionStatus
from ..db.repository import InvestigationRepository
from ..pipeline.models import CASE, Case

log = logging.getLogger(__name__)

# Runs one investigation: (case, run id, step callback) -> the agent report.
RunFn = Callable[[Case, str, OnStep], dict[str, Any]]


@dataclass
class Worker:
    sessions: sessionmaker[Session]
    run: RunFn
    max_attempts: int = 3


def execute(run_id: uuid.UUID, worker: Worker) -> ExecutionStatus | None:
    """Run one queued investigation to a final execution status and return it (None: no such run)."""
    with worker.sessions() as s:
        run = InvestigationRepository(s).get_for_update(run_id)
        if run is None:
            log.warning("run %s does not exist", run_id)
            return None
        if run.is_finished:
            return run.execution_status
        if run.cancel_requested:
            return _finish(s, run_id, "cancelled")
        if run.attempts >= worker.max_attempts:
            return _finish(s, run_id, "failed", error=f"gave up after {run.attempts} attempts")
        run.attempts += 1
        run.execution_status = "running"
        run.started_at = run.started_at or datetime.now(UTC)
        case = CASE.validate_python(run.inputs)
        s.commit()

    def on_step(step: Step) -> bool:
        with worker.sessions() as s:
            repo = InvestigationRepository(s)
            repo.append_event(run_id, step.seq, step.node, summarize(step.node, step.update), step.counters)
            s.commit()
            return not repo.cancel_requested(run_id)

    try:
        report = json.loads(json.dumps(worker.run(case, str(run_id), on_step), default=str))
    except RunCancelled:
        with worker.sessions() as s:
            return _finish(s, run_id, "cancelled")
    except Exception as e:  # noqa: BLE001 - any failure ends the run as failed, never as a finding
        log.exception("run %s failed", run_id)
        with worker.sessions() as s:
            return _finish(s, run_id, "failed", error=f"{type(e).__name__}: {str(e)[:500]}")
    with worker.sessions() as s:
        run = InvestigationRepository(s).get_for_update(run_id)
        assert run is not None
        run.report = report
        run.result_status = report["status"]
        run.cost_usd = Decimal(report["agent"]["cost_usd"])
        run.model_label = report["versions"]["model_label"]
        return _finish(s, run_id, "completed")


def _finish(s: Session, run_id: uuid.UUID, status: ExecutionStatus, *, error: str | None = None) -> ExecutionStatus:
    run = InvestigationRepository(s).get_for_update(run_id)
    assert run is not None
    run.finish(status, error=error)
    s.commit()
    return status
