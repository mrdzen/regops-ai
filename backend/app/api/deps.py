"""FastAPI dependencies (SPEC-005): the shared resources, a database session per request, the visitor cookie and
the rate limit on starting runs.

- Resources (settings, engine, Redis client, catalog, queue) are built once by the app's lifespan and handed to
  every request as lifespan state (`request.state.resources`); routes reach them only through these dependencies.
- The services are built per request from those resources (`Investigations`, `Feed`): a route names the service it
  needs and calls it, as a controller would with constructor injection.
- The visitor cookie holds a random id and its HMAC-SHA256 signature under `cookie_secret`, set by a middleware on
  any response, errors included. A missing, malformed or tampered cookie gets a new id. The id scopes the run
  history and the per-visitor limit; it is not an access control: anyone with a run's id can read that run (Q6).
- The rate limit counts started runs per visitor and per client address in fixed one-hour windows in Redis (`INCR`,
  expiry set on the first hit). Over a limit the request gets 429 with `Retry-After`. Behind a reverse proxy the
  client address is the proxy's unless uvicorn trusts its forwarded headers (SPEC-007).
"""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response
from redis import Redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ..config import Settings
from ..services.catalog import CatalogEntry
from ..services.investigations import Enqueue, InvestigationService, Limit, RunFeed
from .errors import ApiError

VISITOR_COOKIE = "regops_visitor"
COOKIE_MAX_AGE = 365 * 24 * 3600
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


def sign(value: str, secret: str) -> str:
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


class VisitorCookieMiddleware:
    """Pure ASGI middleware: gives every HTTP request a visitor id (`scope["state"]["visitor_id"]`) and, when the
    request carried no valid cookie, adds `Set-Cookie` to whatever response follows, errors included, so a run
    started by a failing request is still the visitor's own. It does not wrap the response body, so the SSE stream
    passes through untouched."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        settings: Settings = scope["state"]["resources"].settings
        secret = settings.cookie_secret
        vid, _, sig = Request(scope).cookies.get(VISITOR_COOKIE, "").partition(".")
        if vid and sig and hmac.compare_digest(sig, sign(vid, secret)):
            scope["state"]["visitor_id"] = vid
            await self.app(scope, receive, send)
            return
        vid = uuid.uuid4().hex
        scope["state"]["visitor_id"] = vid
        cookie = Response()
        cookie.set_cookie(
            VISITOR_COOKIE,
            f"{vid}.{sign(vid, secret)}",
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            path="/",
        )
        set_cookie = [(k, v) for k, v in cookie.raw_headers if k == b"set-cookie"]

        async def send_with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *set_cookie]}
            await send(message)

        await self.app(scope, receive, send_with_cookie)


def visitor_id(request: Request) -> str:
    vid: str = request.state.visitor_id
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
