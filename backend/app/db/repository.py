"""Every read and write of the API tables (SPEC-005). The HTTP services, the worker and the demo seed call this;
nothing else touches the tables.

`create` is idempotent per visitor: a second create with the same `(visitor_id, idempotency_key)` returns the first
run instead of inserting a new one. The check is the database's unique constraint, so two concurrent requests with
the same key cannot both insert. Policy (who may cancel what, when a run is claimed) lives in the services; this module
only states how rows are read and written. The caller commits.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, defer

from .models import ExecutionStatus, Investigation, RunEvent

# Columns a status read never needs: the full agent report and the inputs.
_HEAVY = (defer(Investigation.report), defer(Investigation.inputs))


class InvestigationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- runs -----------------------------------------------------------------------------------------------------

    def create(
        self, *, case_id: str, inputs: dict[str, Any], visitor_id: str | None, idempotency_key: str | None = None
    ) -> tuple[Investigation, bool]:
        """Insert a queued run and return it with `True`; with a key this visitor already used, return that run and
        `False`."""
        stmt = (
            insert(Investigation)
            .values(
                id=uuid.uuid4(),
                case_id=case_id,
                inputs=inputs,
                visitor_id=visitor_id,
                idempotency_key=idempotency_key,
            )
            .on_conflict_do_nothing(constraint="uq_investigations_visitor_idempotency_key")
            .returning(Investigation)
        )
        run = self.session.scalars(stmt).one_or_none()
        if run is not None:
            return run, True
        existing = self.find_by_key(visitor_id, idempotency_key)
        assert existing is not None
        return existing, False

    def find_by_key(self, visitor_id: str | None, idempotency_key: str | None) -> Investigation | None:
        if idempotency_key is None:
            return None
        stmt = select(Investigation).where(
            Investigation.visitor_id == visitor_id, Investigation.idempotency_key == idempotency_key
        )
        return self.session.scalars(stmt).one_or_none()

    def get(self, run_id: uuid.UUID, *, with_report: bool = True) -> Investigation | None:
        return self.session.get(Investigation, run_id, options=() if with_report else _HEAVY)

    def get_for_update(self, run_id: uuid.UUID) -> Investigation | None:
        """The run under a row lock until the caller commits (claims and cancels serialize on it)."""
        return self.session.get(Investigation, run_id, with_for_update=True)

    def execution_status(self, run_id: uuid.UUID) -> ExecutionStatus | None:
        return self.session.scalar(select(Investigation.execution_status).where(Investigation.id == run_id))

    def cancel_requested(self, run_id: uuid.UUID) -> bool:
        return bool(self.session.scalar(select(Investigation.cancel_requested).where(Investigation.id == run_id)))

    def list_for_visitor(self, visitor_id: str, limit: int = 50) -> list[Investigation]:
        stmt = (
            select(Investigation)
            .options(*_HEAVY)
            .where(Investigation.visitor_id == visitor_id)
            .order_by(Investigation.created_at.desc(), Investigation.id)
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    # --- events ---------------------------------------------------------------------------------------------------

    def append_event(
        self, run_id: uuid.UUID, seq: int, node: str, summary: dict[str, Any], counters: dict[str, Any]
    ) -> None:
        """Record a finished node; writing the same `seq` again (a resumed run) is ignored."""
        self.session.execute(
            insert(RunEvent)
            .values(investigation_id=run_id, seq=seq, node=node, summary=summary, counters=counters)
            .on_conflict_do_nothing()
        )

    def events_after(self, run_id: uuid.UUID, after_seq: int, limit: int = 200) -> list[RunEvent]:
        stmt = (
            select(RunEvent)
            .where(RunEvent.investigation_id == run_id, RunEvent.seq > after_seq)
            .order_by(RunEvent.seq)
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    # --- replays --------------------------------------------------------------------------------------------------

    def upsert_replay(self, values: dict[str, Any], events: list[dict[str, Any]]) -> uuid.UUID:
        """Insert or overwrite a run under its recorded id, and replace its events."""
        stmt = insert(Investigation).values(**values)
        self.session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Investigation.id], set_={k: stmt.excluded[k] for k in values if k != "id"}
            )
        )
        run_id: uuid.UUID = values["id"]
        self.session.execute(delete(RunEvent).where(RunEvent.investigation_id == run_id))
        self.session.add_all(RunEvent(investigation_id=run_id, **e) for e in events)
        return run_id
