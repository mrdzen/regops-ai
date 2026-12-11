"""Investigation runs (SPEC-005): start one from the catalog, list the visitor's own, read one and its report."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Response

from ...services import investigations as svc
from ..deps import DbSession, RateLimit, Res, Visitor
from ..errors import ERROR_RESPONSES, ApiError
from ..schemas import CreateInvestigation, InvestigationList, InvestigationOut, Report

router = APIRouter(prefix="/api/v1/investigations", responses=ERROR_RESPONSES)


def _run_or_404(session: DbSession, run_id: uuid.UUID, *, with_report: bool = False) -> svc.Investigation:
    run = svc.get(session, run_id, with_report=with_report)
    if run is None:
        raise ApiError(404, f"no investigation {run_id}")
    return run


@router.post("", status_code=202)
def create(
    body: CreateInvestigation,
    response: Response,
    session: DbSession,
    res: Res,
    visitor: Visitor,
    limit: RateLimit,
    idempotency_key: Annotated[str | None, Header(max_length=200)] = None,
) -> InvestigationOut:
    """Queue a live run of a catalog case; 202 with the run. A repeated `Idempotency-Key` from the same visitor
    returns the first run (200), queues nothing and is not counted by the rate limit."""
    try:
        run, created = svc.start(
            session,
            res.catalog,
            res.enqueue,
            limit,
            case_id=body.case_id,
            visitor_id=visitor,
            idempotency_key=idempotency_key,
        )
    except svc.UnknownCatalogCase:
        raise ApiError(422, f"case_id {body.case_id!r} is not in the demo catalog") from None
    except svc.QueueUnavailable:
        raise ApiError(503, "the run queue is unavailable; try again later") from None
    response.headers["Location"] = f"/api/v1/investigations/{run.id}"
    if not created:
        response.status_code = 200
    return InvestigationOut.model_validate(run)


@router.get("")
def list_mine(session: DbSession, visitor: Visitor) -> InvestigationList:
    return InvestigationList(items=[InvestigationOut.model_validate(r) for r in svc.list_for_visitor(session, visitor)])


@router.get("/{run_id}")
def read(run_id: uuid.UUID, session: DbSession) -> InvestigationOut:
    return InvestigationOut.model_validate(_run_or_404(session, run_id))


@router.get("/{run_id}/report")
def report(run_id: uuid.UUID, session: DbSession) -> Report:
    run = _run_or_404(session, run_id, with_report=True)
    if run.execution_status != "completed" or run.report is None:
        raise ApiError(409, f"investigation {run_id} is {run.execution_status}; the report exists once it is completed")
    return Report.model_validate(run.report)
