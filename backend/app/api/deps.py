"""FastAPI dependencies (SPEC-005): the shared resources, a database session per request, the visitor id and the rate
limit on starting runs.

- Resources (settings, engine, Redis client, catalog, queue) are built once by the app's lifespan and handed to
  every request as lifespan state (`request.state.resources`); routes reach them only through these dependencies.
- The services are built per request from those resources (`Investigations`, `Feed`): a route names the service it
  needs and calls it, as a controller would with constructor injection.
- The visitor id is a random id kept in Starlette's signed session cookie (`SessionMiddleware`, `itsdangerous`, set
  up in `create_app`; SPEC-011). The `visitor_id` dependency creates it on first use; a missing, expired or tampered
  cookie gives an empty session and so a new id. The cookie is re-signed on every response that passes through the
  middleware, error responses included. The id scopes the run history and the per-visitor limit; it is not an access
  control: anyone with a run's id can read that run (Q6).
- The rate limit counts started runs per visitor and per client address in fixed one-hour windows in Redis (`INCR`,
  expiry set on the first hit). Over a limit the request gets 429 with `Retry-After`. Behind a reverse proxy the
  client address is the proxy's unless uvicorn trusts its forwarded headers (SPEC-007).
"""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from redis import Redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..services.catalog import CatalogEntry
from ..services.investigations import Enqueue, InvestigationService, Limit, RunFeed
from .errors import ApiError

VISITOR_COOKIE = "regops_visitor"
COOKIE_MAX_AGE = 365 * 24 * 3600
VISITOR_ID = re.compile(r"[0-9a-f]{32}")
WINDOW_S = 3600


@dataclass
class Resources:
    settings: Settings
    engine: Engine
    sessions: sessionmaker[Session]
    redis: Redis
    catalog: dict[str, CatalogEntry]
    enqueue: Enqueue


def resources(request: Request) -> Resources:
    res: Resources = request.state.resources
    return res


Res = Annotated[Resources, Depends(resources)]


def db_session(res: Res) -> Iterator[Session]:
    with res.sessions() as session:
        yield session


DbSession = Annotated[Session, Depends(db_session)]


def investigation_service(session: DbSession, res: Res) -> InvestigationService:
    return InvestigationService(session, res.catalog, res.enqueue)


Investigations = Annotated[InvestigationService, Depends(investigation_service)]


def run_feed(res: Res) -> RunFeed:
    return RunFeed(res.sessions)


Feed = Annotated[RunFeed, Depends(run_feed)]


def visitor_id(request: Request) -> str:
    vid = request.session.get("visitor_id")
    if not (isinstance(vid, str) and VISITOR_ID.fullmatch(vid)):
        vid = uuid.uuid4().hex
        request.session["visitor_id"] = vid
    return vid


Visitor = Annotated[str, Depends(visitor_id)]


def rate_limiter(request: Request, visitor: Visitor, res: Res) -> Limit:
    """The limit on starting runs, as a callable: the service calls it only once it knows the request would create
    a run (not for an idempotent repeat or an unknown case). Both windows are counted in one Redis round trip."""

    def charge() -> None:
        s = res.settings
        now = time.time()
        window = int(now // WINDOW_S)
        client = request.client.host if request.client else "unknown"
        limits = (("visitor", visitor, s.rate_limit_visitor_per_hour), ("ip", client, s.rate_limit_ip_per_hour))
        pipe = res.redis.pipeline()
        for kind, who, _ in limits:
            key = f"{s.redis_key_prefix}:rl:{kind}:{who}:{window}"
            pipe.incr(key)
            pipe.expire(key, WINDOW_S, nx=True)
        counts = pipe.execute()[::2]
        for (kind, _, limit), count in zip(limits, counts, strict=True):
            if int(count) > limit:
                raise ApiError(
                    429,
                    f"too many investigations started from this {kind}; try again later",
                    headers={"Retry-After": str(int(WINDOW_S - now % WINDOW_S) + 1)},
                )

    return charge


RateLimit = Annotated[Limit, Depends(rate_limiter)]
