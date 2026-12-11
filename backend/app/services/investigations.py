"""Starting, reading and cancelling investigation runs (SPEC-005). Nothing here computes a status or a number.

`start` answers a repeated `Idempotency-Key` with the first run before anything else, so a client retry neither
counts against the rate limit nor queues a second run. For a new run it checks the catalog, charges the rate limit
(`limit`), inserts a queued run, commits, and only then hands the id to the queue, so the worker can always see the
row it is given. If the queue refuses the run, the run is marked `failed` and the error is raised: a run never stays
`queued` with nothing to process it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from sqlalchemy.orm import Session

from ..db.models import ExecutionStatus, Investigation, RunEvent
from ..db.repository import InvestigationRepository
from .catalog import CatalogEntry

Enqueue = Callable[[uuid.UUID], None]
Limit = Callable[[], None]  # raises when the caller is over its rate limit


class UnknownCatalogCase(LookupError):
    pass


class QueueUnavailable(RuntimeError):
    pass


class NotCancellable(RuntimeError):
    pass


def start(
    session: Session,
    catalog: dict[str, CatalogEntry],
    enqueue: Enqueue,
    limit: Limit,
    *,
    case_id: str,
    visitor_id: str,
    idempotency_key: str | None,
) -> tuple[Investigation, bool]:
    repo = InvestigationRepository(session)
    if (first := repo.find_by_key(visitor_id, idempotency_key)) is not None:
        return first, False
    entry = catalog.get(case_id)
    if entry is None:
        raise UnknownCatalogCase(case_id)
    limit()
    run, created = repo.create(
        case_id=case_id, inputs=dict(entry.case), visitor_id=visitor_id, idempotency_key=idempotency_key
    )
    session.commit()
    if not created:  # a concurrent request with the same key inserted first
        return run, False
    try:
        enqueue(run.id)
    except Exception as e:
        run.finish("failed", error=f"could not enqueue: {type(e).__name__}")
        session.commit()
        raise QueueUnavailable("the run queue is unavailable") from e
    return run, True


def get(session: Session, run_id: uuid.UUID, *, with_report: bool = False) -> Investigation | None:
    return InvestigationRepository(session).get(run_id, with_report=with_report)


def execution_status(session: Session, run_id: uuid.UUID) -> ExecutionStatus | None:
    return InvestigationRepository(session).execution_status(run_id)


def list_for_visitor(session: Session, visitor_id: str) -> list[Investigation]:
    return InvestigationRepository(session).list_for_visitor(visitor_id)


def events_after(session: Session, run_id: uuid.UUID, after_seq: int) -> list[RunEvent]:
    return InvestigationRepository(session).events_after(run_id, after_seq)


def cancel(session: Session, run_id: uuid.UUID) -> Investigation | None:
    """Ask a run to stop. A queued run is cancelled at once (the worker then skips it); a running one gets
    `cancel_requested` and stops after its current node. A replay or a finished run raises NotCancellable."""
    run = InvestigationRepository(session).get_for_update(run_id)
    if run is None:
        return None
    if run.is_replay or run.is_finished:
        session.rollback()
        reason = "a replay is a recording" if run.is_replay else f"the investigation is already {run.execution_status}"
        raise NotCancellable(f"{reason} and cannot be cancelled")
    run.cancel_requested = True
    if run.execution_status == "queued":
        run.finish("cancelled")
    session.commit()
    return run
