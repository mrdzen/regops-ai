"""Reads and writes of investigation runs (SPEC-005 phase 3). Services call this; nothing else touches the tables.

`create` is idempotent per visitor: a second create with the same `(visitor_id, idempotency_key)` returns the first
run instead of inserting a new one. The check is the database's unique constraint, so two concurrent requests with
the same key cannot both insert. (The worker writes its own rows in `app/services/runs.py`.)
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import FINISHED, Investigation, RunEvent


class InvestigationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        case_id: str,
        inputs: dict[str, Any],
        visitor_id: str | None,
        idempotency_key: str | None = None,
        is_replay: bool = False,
        run_id: uuid.UUID | None = None,
    ) -> tuple[Investigation, bool]:
        """Insert a queued run and return it with `True`; with a key this visitor already used, return that run and
        `False`. The caller commits."""
        values = {
            "id": run_id or uuid.uuid4(),
            "case_id": case_id,
            "inputs": inputs,
            "visitor_id": visitor_id,
            "idempotency_key": idempotency_key,
            "is_replay": is_replay,
        }
        stmt = (
            insert(Investigation)
            .values(**values)
            .on_conflict_do_nothing(constraint="uq_investigations_visitor_idempotency_key")
            .returning(Investigation.id)
        )
        new_id = self.session.execute(stmt).scalar_one_or_none()
        if new_id is not None:
            return self.session.get_one(Investigation, new_id), True
        existing = self.session.execute(
            select(Investigation).where(
                Investigation.visitor_id == visitor_id, Investigation.idempotency_key == idempotency_key
            )
        ).scalar_one()
        return existing, False

    def get(self, run_id: uuid.UUID) -> Investigation | None:
        return self.session.get(Investigation, run_id)

    def list_for_visitor(self, visitor_id: str, limit: int = 50) -> list[Investigation]:
        stmt = (
            select(Investigation)
            .where(Investigation.visitor_id == visitor_id)
            .order_by(Investigation.created_at.desc(), Investigation.id)
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars())

    def events_after(self, run_id: uuid.UUID, after_seq: int, limit: int = 200) -> list[RunEvent]:
        stmt = (
            select(RunEvent)
            .where(RunEvent.investigation_id == run_id, RunEvent.seq > after_seq)
            .order_by(RunEvent.seq)
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars())

    def request_cancel(self, run_id: uuid.UUID) -> tuple[Investigation | None, bool]:
        """Set `cancel_requested` on an unfinished live run, and cancel it at once while it is still queued (the worker
        then finds it finished and skips it). Returns the run (None when there is none) and whether it accepted the
        request; a finished run or a replay does not."""
        run = self.session.get(Investigation, run_id, with_for_update=True)
        if run is None or run.is_replay or run.execution_status in FINISHED:
            return run, False
        run.cancel_requested = True
        if run.execution_status == "queued":
            run.execution_status = "cancelled"
            run.finished_at = datetime.now(UTC)
        return run, True
