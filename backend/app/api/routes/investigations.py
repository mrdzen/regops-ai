"""Investigation runs (SPEC-005): start one from the catalog, list the visitor's own, read one and its report, and
cancel one. The routes only translate HTTP to `InvestigationService` calls; a service failure becomes its status
code in `api/errors.py`."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Response

from ..deps import Investigations, RateLimit, Visitor
from ..errors import responses
from ..schemas import CreateInvestigation, InvestigationList, InvestigationOut, Report

router = APIRouter(prefix="/api/v1/investigations", tags=["investigations"])


@router.post(
    "",
    status_code=202,
    responses={
        200: {"model": InvestigationOut, "description": "A repeated Idempotency-Key: the first run, nothing queued"},
        **responses(422, 429, 503),
    },
)
def create(
    body: CreateInvestigation,
    response: Response,
    investigations: Investigations,
    visitor: Visitor,
    limit: RateLimit,
    idempotency_key: Annotated[str | None, Header(max_length=200)] = None,
) -> InvestigationOut:
    """Queue a live run of a catalog case; 202 with the run. A repeated `Idempotency-Key` from the same visitor
    returns the first run (200), queues nothing and is not counted by the rate limit; the same key for another case
    is refused (422)."""
    run, created = investigations.start(body.case_id, visitor_id=visitor, idempotency_key=idempotency_key, limit=limit)
    response.headers["Location"] = f"/api/v1/investigations/{run.id}"
    if not created:
        response.status_code = 200
    return InvestigationOut.model_validate(run)


@router.get("")
def list_mine(investigations: Investigations, visitor: Visitor) -> InvestigationList:
    """The visitor's own runs, newest first (at most 50)."""
    return InvestigationList(
        items=[InvestigationOut.model_validate(r) for r in investigations.list_for_visitor(visitor)]
    )


@router.get("/{run_id}", responses=responses(404, 422))
def read(run_id: uuid.UUID, investigations: Investigations) -> InvestigationOut:
    return InvestigationOut.model_validate(investigations.get(run_id))


@router.get("/{run_id}/report", responses=responses(404, 409, 422), response_model_exclude_unset=True)
def report(run_id: uuid.UUID, investigations: Investigations) -> Report:
    """The agent report of a completed run, with only the keys the stored report has; 409 until then."""
    return Report.model_validate(investigations.report(run_id))


@router.post("/{run_id}/cancel", status_code=202, responses=responses(404, 409, 422))
def cancel(run_id: uuid.UUID, investigations: Investigations) -> InvestigationOut:
    """Ask a run to stop. A queued run is cancelled at once; a running one stops after its current step. 409 for a
    finished run or a replay."""
    return InvestigationOut.model_validate(investigations.cancel(run_id))
