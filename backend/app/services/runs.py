"""Executing one queued run in the worker (SPEC-005 phase 5). Celery calls `execute`; everything else is here so it
can be tested without a broker.

- `execute` claims the run under a row lock: a finished run (a redelivery after completion) is left alone, a run with
  `cancel_requested` becomes `cancelled`, a run delivered more than `max_attempts` times becomes `failed`. Otherwise it
  counts the attempt, marks it `running`, and runs the agent through `run` with a step callback.
- The callback writes one `run_events` row per finished node (`seq` is the checkpoint step; a repeated write after a
  resume is ignored) and stops the run when `cancel_requested` is set.
- A completed run stores the agent report exactly as JSON (money as decimal strings), its status as the result
  status, and its cost. Any exception makes the run `failed` with the error text and no result status: a technical
  failure is never a finding.
- Event summaries copy only allowlisted, non-model-text fields of each node's update (`summarize`).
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

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from ..agent.graph import OnStep, RunCancelled
from ..db.models import FINISHED, Investigation, RunEvent
from ..pipeline.models import CASE, Case

log = logging.getLogger(__name__)

# Runs one investigation: (case, run id, step callback) -> the agent report.
RunFn = Callable[[Case, str, OnStep], dict[str, Any]]


@dataclass
class Worker:
    sessions: sessionmaker[Session]
    run: RunFn
    max_attempts: int = 3


def _jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, default=str))


def _current_cycle(tool_log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not tool_log:
        return []
    last = tool_log[-1].get("cycle")
    return [
        {"tool": t.get("tool"), "args": t.get("args"), "ok": t.get("ok"), "error": t.get("error")}
        for t in tool_log
        if t.get("cycle") == last
    ]


def summarize(node: str, update: dict[str, Any]) -> dict[str, Any]:
    """What a node did, for the event stream: statuses, routing, tool names and arguments, evidence ids, counts and the
    stop reason. Model text (messages, drafts, claim wording) is never copied."""
    u = update
    out: dict[str, Any]
    if node == "baseline":
        out = {
            "baseline_status": u.get("baseline_status"),
            "filings": len(u.get("filings") or []),
            "evidence": len(u.get("baseline_evidence") or []),
        }
    elif node == "route":
        out = {k: u.get(k) for k in ("routing", "goal", "routing_reason")}
    elif node == "plan":
        msgs = u.get("messages") or []
        calls = getattr(msgs[-1], "tool_calls", None) or [] if msgs else []
        out = {"requested_tools": [c.get("name") for c in calls]}
    elif node == "act":
        out = {
            "tools": _current_cycle(u.get("tool_log") or []),
            "new_evidence_ids": [
                f.get("evidence_id")
                for f in (u.get("findings") or [])
                if f.get("cycle") == ((u.get("tool_log") or [{}])[-1].get("cycle"))
            ],
        }
    elif node == "verify":
        out = {k: u.get(k) for k in ("status", "status_changed_by", "confirming_evidence_ids")}
    elif node == "final_gate":
        cause = u.get("cause") or {}
        out = {"cause_label": cause.get("label"), "claims_kept": len(cause.get("claims") or [])}
    elif node == "persist":
        rep = u.get("report") or {}
        out = {k: rep.get(k) for k in ("status", "baseline_status", "routing")}
    else:
        out = {}
    for k in ("stop_reason",):
        if u.get(k):
            out[k] = u[k]
    return _jsonable(out)


def execute(run_id: uuid.UUID, worker: Worker) -> str:
    """Run one queued investigation to a final execution status and return that status."""
    with worker.sessions() as s:
        run = s.get(Investigation, run_id, with_for_update=True)
        if run is None:
            log.warning("run %s does not exist", run_id)
            return "missing"
        if run.execution_status in FINISHED:
            return run.execution_status
        if run.cancel_requested:
            return _finish(s, run, "cancelled")
        if run.attempts >= worker.max_attempts:
            return _finish(s, run, "failed", error=f"gave up after {run.attempts} attempts")
        run.attempts += 1
        run.execution_status = "running"
        run.started_at = run.started_at or datetime.now(UTC)
        case = CASE.validate_python(run.inputs)
        s.commit()

    counters: dict[str, Any] = {}

    def on_step(step: int, node: str, update: dict[str, Any]) -> bool:
        if update.get("counters"):
            counters.update(_jsonable({k: v for k, v in update["counters"].items() if k != "started_at"}))
        with worker.sessions() as s:
            s.execute(
                insert(RunEvent)
                .values(
                    investigation_id=run_id,
                    seq=step,
                    node=node,
                    summary=summarize(node, update),
                    counters=dict(counters),
                )
                .on_conflict_do_nothing()
            )
            cancel = s.execute(select(Investigation.cancel_requested).where(Investigation.id == run_id)).scalar_one()
            s.commit()
        return not cancel

    try:
        report = worker.run(case, str(run_id), on_step)
    except RunCancelled:
        with worker.sessions() as s:
            return _finish(s, s.get_one(Investigation, run_id), "cancelled")
    except Exception as e:  # noqa: BLE001 - any failure ends the run as failed, never as a finding
        log.exception("run %s failed", run_id)
        with worker.sessions() as s:
            return _finish(s, s.get_one(Investigation, run_id), "failed", error=f"{type(e).__name__}: {str(e)[:500]}")
    stored = _jsonable(report)
    with worker.sessions() as s:
        run = s.get_one(Investigation, run_id)
        run.report = stored
        run.result_status = stored["status"]
        run.cost_usd = Decimal(stored["agent"]["cost_usd"])
        run.model_label = stored["versions"]["model_label"]
        return _finish(s, run, "completed")


def _finish(s: Session, run: Investigation, status: str, *, error: str | None = None) -> str:
    run.execution_status = status
    run.error = error
    run.finished_at = datetime.now(UTC)
    s.commit()
    return status
