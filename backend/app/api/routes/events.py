"""Live progress of a run as server-sent events (SPEC-005 phase 6).

`GET /api/v1/investigations/{id}/events` sends one `step` event per finished graph node, with the node's sequence
number as the SSE id, then one `end` event carrying the run once it is finished, and closes. It polls `run_events`
(about twice a second) instead of holding a broker subscription: the table is the record, so a reconnecting browser
gets exactly what it missed by sending `Last-Event-ID`. A connection is closed after `SSE_MAX_DURATION_S`; the
browser's EventSource reconnects on its own and resumes from the last id.

The stream is an async generator served by FastAPI's `EventSourceResponse` (which also sends keep-alive comments).
Each poll runs `RunFeed` in the thread pool, in a short session of its own, so an open stream holds neither a
database connection nor a worker thread between polls. An unknown run is 404 before the stream opens.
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

from ..deps import Feed, Res
from ..errors import responses
from ..schemas import InvestigationOut, RunEventOut

router = APIRouter(prefix="/api/v1/investigations", tags=["investigations"])


def known_run(run_id: uuid.UUID, feed: Feed) -> uuid.UUID:
    return feed.require(run_id)


@router.get("/{run_id}/events", response_class=EventSourceResponse, responses=responses(404, 422))
async def events(
    run_id: Annotated[uuid.UUID, Depends(known_run)],
    feed: Feed,
    res: Res,
    last_event_id: Annotated[int | None, Header(ge=-1)] = None,
) -> AsyncIterator[ServerSentEvent]:
    settings = res.settings
    after = -1 if last_event_id is None else last_event_id
    deadline = time.monotonic() + settings.sse_max_duration_s
    yield ServerSentEvent(retry=int(settings.sse_poll_interval_s * 4000))
    while time.monotonic() < deadline:
        done, batch = await run_in_threadpool(feed.poll, run_id, after)
        for e in batch:
            yield ServerSentEvent(data=RunEventOut.model_validate(e), event="step", id=str(e.seq))
            after = e.seq
        if done and not batch:
            final = await run_in_threadpool(feed.final, run_id)
            yield ServerSentEvent(data=InvestigationOut.model_validate(final), event="end")
            return
        if not batch:
            await asyncio.sleep(settings.sse_poll_interval_s)
