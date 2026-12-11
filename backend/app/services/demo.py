"""Recorded demo runs (SPEC-005, Q10): export a finished live run to a file, seed those files as replays.

`export_run` writes one completed run and its events to `<dir>/<case_id>.json`: the run's inputs, report, statuses,
cost and timings, and every event. The visitor id and idempotency key are not exported. `seed` inserts or updates each
file's run under its recorded id with `is_replay = true` and replaces its events, so seeding twice gives the same rows
and a catalog entry's `replay_run_id` keeps pointing at it. A replay is read through the same routes as a live run.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db.models import Investigation, RunEvent

RUN_FIELDS = (
    "id",
    "case_id",
    "inputs",
    "execution_status",
    "attempts",
    "report",
    "result_status",
    "cost_usd",
    "model_label",
    "created_at",
    "started_at",
    "finished_at",
)
EVENT_FIELDS = ("seq", "node", "summary", "counters", "created_at")
REPLAY_VISITOR = "replay"


class NotExportable(RuntimeError):
    pass


def _plain(v: Any) -> Any:
    if isinstance(v, uuid.UUID | Decimal):
        return str(v)
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def export_run(session: Session, run_id: uuid.UUID, out_dir: Path) -> Path:
    run = session.get(Investigation, run_id)
    if run is None:
        raise NotExportable(f"no investigation {run_id}")
    if run.execution_status != "completed" or run.report is None:
        raise NotExportable(f"investigation {run_id} is {run.execution_status}; only a completed run is exported")
    events = session.execute(
        select(RunEvent).where(RunEvent.investigation_id == run_id).order_by(RunEvent.seq)
    ).scalars()
    doc = {
        "run": {f: _plain(getattr(run, f)) for f in RUN_FIELDS},
        "events": [{f: _plain(getattr(e, f)) for f in EVENT_FIELDS} for e in events],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{run.case_id}.json"
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def seed(session: Session, in_dir: Path) -> list[uuid.UUID]:
    """Load every `*.json` export in `in_dir` as a replay; returns the seeded run ids in file-name order."""
    seeded: list[uuid.UUID] = []
    for path in sorted(in_dir.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        r = doc["run"]
        run_id = uuid.UUID(r["id"])
        values: dict[str, Any] = {
            "id": run_id,
            "visitor_id": REPLAY_VISITOR,
            "idempotency_key": None,
            "case_id": r["case_id"],
            "inputs": r["inputs"],
            "is_replay": True,
            "execution_status": r["execution_status"],
            "cancel_requested": False,
            "attempts": r["attempts"],
            "error": None,
            "report": r["report"],
            "result_status": r["result_status"],
            "cost_usd": None if r["cost_usd"] is None else Decimal(r["cost_usd"]),
            "model_label": r["model_label"],
            "created_at": datetime.fromisoformat(r["created_at"]),
            "started_at": r["started_at"] and datetime.fromisoformat(r["started_at"]),
            "finished_at": r["finished_at"] and datetime.fromisoformat(r["finished_at"]),
        }
        stmt = insert(Investigation).values(**values)
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Investigation.id], set_={k: stmt.excluded[k] for k in values if k != "id"}
            )
        )
        session.execute(delete(RunEvent).where(RunEvent.investigation_id == run_id))
        for e in doc["events"]:
            session.add(
                RunEvent(
                    investigation_id=run_id,
                    seq=e["seq"],
                    node=e["node"],
                    summary=e["summary"],
                    counters=e["counters"],
                    created_at=datetime.fromisoformat(e["created_at"]),
                )
            )
        seeded.append(run_id)
    session.commit()
    return seeded
