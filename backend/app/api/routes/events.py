"""Live progress of a run as server-sent events, and cancel (SPEC-005 phase 6).

`GET /api/v1/investigations/{id}/events` sends one `step` event per finished graph node, with the node's sequence
number as the SSE id, then one `end` event carrying the run once it is finished, and closes. It polls `run_events`
(about twice a second) instead of holding a broker subscription: the table is the record, so a reconnecting browser
gets exactly what it missed by sending `Last-Event-ID`. A connection is closed after `SSE_MAX_DURATION_S`; the
browser's EventSource reconnects on its own and resumes from the last id.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Header
from fastapi.responses import StreamingResponse

from ...services import investigations as svc
from ..deps import DbSession, Res
from ..errors import ApiError
from ..schemas import InvestigationOut, RunEventOut

router = APIRouter(prefix="/api/v1/investigations")

FINISHED = {"completed", "failed", "cancelled"}


def _frame(event: str, data: str, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {data}\n\n"


@router.get("/{run_id}/events", response_class=StreamingResponse)
def events(
    run_id: uuid.UUID,
    session: DbSession,
    res: Res,
    last_event_id: Annotated[int | None, Header(ge=-1)] = None,
) -> StreamingResponse:
    if svc.get(session, run_id) is None:
        raise ApiError(404, f"no investigation {run_id}")
    settings = res.settings

    def stream() -> Iterator[str]:
        after = -1 if last_event_id is None else last_event_id
        started = last_sent = time.monotonic()
        yield f"retry: {int(settings.sse_poll_interval_s * 4000)}\n\n"
        while True:
            with res.sessions() as s:
                # read the run first: a run seen finished has written all its events, so they are read below
                run = svc.get(s, run_id)
                batch = svc.events_after(s, run_id, after)
                frames = [_frame("step", RunEventOut.model_validate(e).model_dump_json(), e.seq) for e in batch]
                if batch:
                    after = batch[-1].seq
                end = run is None or run.execution_status in FINISHED
                end_frame = _frame("end", InvestigationOut.model_validate(run).model_dump_json()) if run else ""
            yield from frames
            now = time.monotonic()
            if frames:
                last_sent = now
            if end and not frames:
                yield end_frame or _frame("end", json.dumps({"id": str(run_id)}))
                return
            if now - started >= settings.sse_max_duration_s:
                return
            if now - last_sent >= settings.sse_keepalive_s:
                yield ": keep-alive\n\n"
                last_sent = now
            if not frames:
                time.sleep(settings.sse_poll_interval_s)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
