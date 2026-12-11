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

from ..db.models import Investigation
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
