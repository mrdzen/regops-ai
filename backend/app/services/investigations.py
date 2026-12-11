"""Starting, reading and cancelling investigation runs (SPEC-005). Nothing here computes a status or a number.

- `InvestigationService` serves one request on that request's session. `start` answers a repeated `Idempotency-Key`
  with the first run before anything else, so a client retry neither counts against the rate limit nor queues a
  second run; a key reused for another case is refused (`IdempotencyKeyReused`). For a new run it checks the
  catalog, charges the rate limit (`limit`), inserts a queued run, commits, and only then hands the id to the
  queue, so the worker can always see the row it is given. If the queue refuses the run, the run is marked `failed`
  and the error is raised: a run never stays `queued` with nothing to process it.
- `RunFeed` serves the event stream. Each read opens and closes its own short session, so an open stream holds no
  database connection between reads.
- Failures are `ServiceError` subclasses that know nothing of HTTP; `api/errors.py` maps each one to a status code.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from ..db.models import FINISHED, Investigation, RunEvent
from ..db.repository import InvestigationRepository
from .catalog import CatalogEntry

Enqueue = Callable[[uuid.UUID], None]
Limit = Callable[[], None]  # raises when the caller is over its rate limit


class ServiceError(Exception):
    """A request the service refuses; the message is safe to show to the visitor."""


class RunNotFound(ServiceError):
    def __init__(self, run_id: uuid.UUID) -> None:
        super().__init__(f"no investigation {run_id}")


class UnknownCatalogCase(ServiceError):
    def __init__(self, case_id: str) -> None:
        super().__init__(f"case_id {case_id!r} is not in the demo catalog")


class IdempotencyKeyReused(ServiceError):
    def __init__(self, key: str, case_id: str) -> None:
        super().__init__(f"Idempotency-Key {key!r} was already used to start case {case_id}")


class NotCancellable(ServiceError):
    pass


class ReportNotReady(ServiceError):
    def __init__(self, run: Investigation) -> None:
        super().__init__(f"investigation {run.id} is {run.execution_status}; the report exists once it is completed")


class QueueUnavailable(ServiceError):
    def __init__(self) -> None:
        super().__init__("the run queue is unavailable; try again later")


class InvestigationService:
    def __init__(self, session: Session, catalog: Mapping[str, CatalogEntry], enqueue: Enqueue) -> None:
        self.session = session
        self.repo = InvestigationRepository(session)
        self.catalog = catalog
        self.enqueue = enqueue

    def start(
        self, case_id: str, *, visitor_id: str, idempotency_key: str | None, limit: Limit
    ) -> tuple[Investigation, bool]:
        """Queue a live run of a catalog case; the run and whether it was created by this call."""
        if (first := self.repo.find_by_key(visitor_id, idempotency_key)) is not None:
            return self._repeat(first, case_id), False
        entry = self.catalog.get(case_id)
        if entry is None:
            raise UnknownCatalogCase(case_id)
        limit()
        run, created = self.repo.create(
            case_id=case_id, inputs=dict(entry.case), visitor_id=visitor_id, idempotency_key=idempotency_key
        )
        self.session.commit()
        if not created:  # a concurrent request with the same key inserted first
            return self._repeat(run, case_id), False
        try:
            self.enqueue(run.id)
        except Exception as e:
            run.finish("failed", error=f"could not enqueue: {type(e).__name__}")
            self.session.commit()
            raise QueueUnavailable() from e
        return run, True

    @staticmethod
    def _repeat(first: Investigation, case_id: str) -> Investigation:
        if first.case_id != case_id:
            assert first.idempotency_key is not None
            raise IdempotencyKeyReused(first.idempotency_key, first.case_id)
        return first

    def get(self, run_id: uuid.UUID) -> Investigation:
        """The run without its report (status reads never load it)."""
        run = self.repo.get(run_id, with_report=False)
        if run is None:
            raise RunNotFound(run_id)
        return run

    def report(self, run_id: uuid.UUID) -> dict[str, Any]:
        run = self.repo.get(run_id, with_report=True)
        if run is None:
            raise RunNotFound(run_id)
        if run.execution_status != "completed" or run.report is None:
            raise ReportNotReady(run)
        return run.report

    def list_for_visitor(self, visitor_id: str) -> list[Investigation]:
        return self.repo.list_for_visitor(visitor_id)

    def cancel(self, run_id: uuid.UUID) -> Investigation:
        """Ask a run to stop. A queued run is cancelled at once (the worker then skips it); a running one gets
        `cancel_requested` and stops after its current node. A replay or a finished run raises NotCancellable."""
        run = self.repo.get_for_update(run_id)
        if run is None:
            raise RunNotFound(run_id)
        if run.is_replay or run.is_finished:
            self.session.rollback()
            reason = (
                "a replay is a recording" if run.is_replay else f"the investigation is already {run.execution_status}"
            )
            raise NotCancellable(f"{reason} and cannot be cancelled")
        run.cancel_requested = True
        if run.execution_status == "queued":
            run.finish("cancelled")
        self.session.commit()
        return run


class RunFeed:
    """What the event stream reads, each read in a short session of its own."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self.sessions = sessions

    def require(self, run_id: uuid.UUID) -> uuid.UUID:
        with self.sessions() as s:
            if InvestigationRepository(s).execution_status(run_id) is None:
                raise RunNotFound(run_id)
        return run_id

    def poll(self, run_id: uuid.UUID, after_seq: int) -> tuple[bool, list[RunEvent]]:
        """Whether the run is finished, and its events after `after_seq`."""
        with self.sessions() as s:
            repo = InvestigationRepository(s)
            # status first: a run seen finished has written all its events, so the read below has them all
            done = repo.execution_status(run_id) in FINISHED
            return done, repo.events_after(run_id, after_seq)

    def final(self, run_id: uuid.UUID) -> Investigation:
        with self.sessions() as s:
            run = InvestigationRepository(s).get(run_id, with_report=False)
            if run is None:
                raise RunNotFound(run_id)
            return run
