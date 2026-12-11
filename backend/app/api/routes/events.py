"""Live progress of a run as server-sent events, and cancel (SPEC-005 phase 6).

`GET /api/v1/investigations/{id}/events` sends one `step` event per finished graph node, with the node's sequence
number as the SSE id, then one `end` event carrying the run once it is finished, and closes. It polls `run_events`
(about twice a second) instead of holding a broker subscription: the table is the record, so a reconnecting browser
gets exactly what it missed by sending `Last-Event-ID`. A connection is closed after `SSE_MAX_DURATION_S`; the
browser's EventSource reconnects on its own and resumes from the last id.

The stream is an async generator served by FastAPI's `EventSourceResponse` (which also sends keep-alive comments).
Each poll opens a short session in the thread pool and reads only the status and the new events, so an open stream
holds neither a database connection nor a worker thread between polls.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.sse import EventSourceResponse, ServerSentEvent
from starlette.concurrency import run_in_threadpool

from ...db.models import FINISHED
from ...services import investigations as svc
from ..deps import DbSession, Res
from ..errors import ERROR_RESPONSES, ApiError
from ..schemas import InvestigationOut, RunEventOut

router = APIRouter(prefix="/api/v1/investigations", responses=ERROR_RESPONSES)


def existing_run(run_id: uuid.UUID, res: Res) -> uuid.UUID:
    """404 before the stream opens; its own short session, so none stays open while streaming."""
    with res.sessions() as s:
        if svc.execution_status(s, run_id) is None:
            raise ApiError(404, f"no investigation {run_id}")
    return run_id


@router.get("/{run_id}/events", response_class=EventSourceResponse)
async def events(
    run_id: Annotated[uuid.UUID, Depends(existing_run)],
    res: Res,
    last_event_id: Annotated[int | None, Header(ge=-1)] = None,
) -> AsyncIterator[ServerSentEvent]:
    settings = res.settings

    def poll(after: int) -> tuple[bool, list[RunEventOut]]:
        with res.sessions() as s:
            # status first: a run seen finished has written all its events, so the read below has them all
            done = svc.execution_status(s, run_id) in FINISHED
            return done, [RunEventOut.model_validate(e) for e in svc.events_after(s, run_id, after)]

    def final() -> InvestigationOut:
        with res.sessions() as s:
            return InvestigationOut.model_validate(svc.get(s, run_id))

    after = -1 if last_event_id is None else last_event_id
    deadline = time.monotonic() + settings.sse_max_duration_s
    yield ServerSentEvent(retry=int(settings.sse_poll_interval_s * 4000))
    while time.monotonic() < deadline:
        done, batch = await run_in_threadpool(poll, after)
        for e in batch:
            yield ServerSentEvent(data=e, event="step", id=str(e.seq))
            after = e.seq
        if done and not batch:
            yield ServerSentEvent(data=await run_in_threadpool(final), event="end")
            return
        if not batch:
            await asyncio.sleep(settings.sse_poll_interval_s)


@router.post("/{run_id}/cancel", status_code=202)
def cancel(run_id: uuid.UUID, session: DbSession) -> InvestigationOut:
    """Ask a run to stop. A queued run is cancelled at once; a running one stops after its current step. 409 for a
    finished run or a replay."""
    try:
        run = svc.cancel(session, run_id)
    except svc.NotCancellable as e:
        raise ApiError(409, str(e)) from None
    if run is None:
        raise ApiError(404, f"no investigation {run_id}")
    return InvestigationOut.model_validate(run)
