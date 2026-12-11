"""Recorded demo runs (SPEC-005, Q10): export a finished live run to a file, seed those files as replays.

`export_run` writes one completed run and its events to `<dir>/<case_id>.json`: the run's inputs, report, statuses,
cost and timings, and every event (`RunExport`). The visitor id and idempotency key are not exported. `seed`
validates each file against the same model and inserts or updates its run under the recorded id as a replay
(`is_replay`, visitor `replay`), replacing its events, so seeding twice gives the same rows and a catalog entry's
`replay_run_id` keeps pointing at it. A replay is read through the same routes as a live run.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..db.models import ExecutionStatus
from ..db.repository import InvestigationRepository

REPLAY_VISITOR = "replay"


class EventExport(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    seq: int
    node: str
    summary: dict[str, Any]
    counters: dict[str, Any]
    created_at: datetime


class RunFields(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    case_id: str
    inputs: dict[str, Any]
    execution_status: ExecutionStatus
    attempts: int
    report: dict[str, Any]
    result_status: str | None
    cost_usd: Decimal | None
    model_label: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class RunExport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: RunFields
    events: list[EventExport]


class NotExportable(RuntimeError):
    pass


def export_run(session: Session, run_id: uuid.UUID, out_dir: Path) -> Path:
    run = InvestigationRepository(session).get(run_id)
    if run is None:
        raise NotExportable(f"no investigation {run_id}")
    if run.execution_status != "completed" or run.report is None:
        raise NotExportable(f"investigation {run_id} is {run.execution_status}; only a completed run is exported")
    doc = RunExport(run=RunFields.model_validate(run), events=[EventExport.model_validate(e) for e in run.events])
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{run.case_id}.json"
    path.write_text(doc.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def seed(session: Session, in_dir: Path) -> list[uuid.UUID]:
    """Load every `*.json` export in `in_dir` as a replay; returns the seeded run ids in file-name order."""
    repo = InvestigationRepository(session)
    seeded = []
    for path in sorted(in_dir.glob("*.json")):
        doc = RunExport.model_validate_json(path.read_text(encoding="utf-8"))
        values = doc.run.model_dump() | {
            "visitor_id": REPLAY_VISITOR,
            "idempotency_key": None,
            "is_replay": True,
            "cancel_requested": False,
            "error": None,
        }
        seeded.append(repo.upsert_replay(values, [e.model_dump() for e in doc.events]))
    session.commit()
    return seeded
