"""Starting and reading investigation runs (SPEC-005 phase 4).

`start` validates the case against the catalog, inserts a queued run (idempotent per visitor and key), commits, and
only then hands the run id to the queue, so the worker can always see the row it is given. If the queue refuses the
run, the run is marked `failed` and the error is raised: a run never stays `queued` with nothing to process it.
Nothing here computes a status or a number.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..db.models import Investigation, RunEvent
from ..db.repository import InvestigationRepository
from .catalog import CatalogEntry

Enqueue = Callable[[uuid.UUID], None]


class UnknownCatalogCase(LookupError):
    pass


class QueueUnavailable(RuntimeError):
    pass


def start(
    session: Session,
    catalog: dict[str, CatalogEntry],
    enqueue: Enqueue,
    *,
    case_id: str,
    visitor_id: str,
    idempotency_key: str | None,
) -> tuple[Investigation, bool]:
    entry = catalog.get(case_id)
    if entry is None:
        raise UnknownCatalogCase(case_id)
    repo = InvestigationRepository(session)
    run, created = repo.create(
        case_id=case_id, inputs=dict(entry.case), visitor_id=visitor_id, idempotency_key=idempotency_key
    )
    session.commit()
    if not created:
        return run, False
    try:
        enqueue(run.id)
    except Exception as e:
        run.execution_status = "failed"
        run.error = f"could not enqueue: {type(e).__name__}"
        run.finished_at = datetime.now(UTC)
        session.commit()
        raise QueueUnavailable("the run queue is unavailable") from e
    return run, True


def get(session: Session, run_id: uuid.UUID) -> Investigation | None:
    return InvestigationRepository(session).get(run_id)


def list_for_visitor(session: Session, visitor_id: str) -> list[Investigation]:
    return InvestigationRepository(session).list_for_visitor(visitor_id)


class NotCancellable(RuntimeError):
    pass


def events_after(session: Session, run_id: uuid.UUID, after_seq: int) -> list[RunEvent]:
    return InvestigationRepository(session).events_after(run_id, after_seq)


def cancel(session: Session, run_id: uuid.UUID) -> Investigation | None:
    """Ask for a run to stop. A queued run is cancelled at once; a running one stops after its current step (the
    worker checks the flag between nodes). A finished run or a replay cannot be cancelled (NotCancellable)."""
    run, accepted = InvestigationRepository(session).request_cancel(run_id)
    if run is None:
        return None
    if not accepted:
        session.rollback()
        if run.is_replay:
            raise NotCancellable("a replay is a recording and cannot be cancelled")
        raise NotCancellable(f"the investigation is already {run.execution_status}")
    session.commit()
    return run
