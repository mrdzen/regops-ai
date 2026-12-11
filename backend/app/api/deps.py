"""FastAPI dependencies (SPEC-005): the shared resources, a database session per request, the visitor cookie and
the rate limit on starting runs.

- Resources (settings, engine, Redis client, catalog, queue) are built once by the app factory and kept on
  `app.state`; routes reach them only through these dependencies.
- The visitor cookie holds a random id and its HMAC-SHA256 signature under `cookie_secret`, set by a middleware on
  any response, errors included. A missing, malformed or tampered cookie gets a new id. The id scopes the run history and the per-visitor limit; it is not an access
  control: anyone with a run's id can read that run (Q6).
- The rate limit counts `POST /investigations` per visitor and per client address in fixed one-hour windows in Redis
  (`INCR`, expiry set on the first hit). Over a limit the request gets 429 with `Retry-After`.
"""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from redis import Redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..services.catalog import CatalogEntry
from ..services.investigations import Enqueue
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
    res: Resources = request.app.state.resources
    return res


Res = Annotated[Resources, Depends(resources)]


def db_session(res: Res) -> Iterator[Session]:
    with res.sessions() as session:
        yield session


DbSession = Annotated[Session, Depends(db_session)]


def sign(value: str, secret: str) -> str:
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def install_visitor_cookie(app: FastAPI) -> None:
    """Give every request a visitor id, and set the cookie on whatever response follows, errors included, when the
    request did not carry a valid one (so a run started by a failing request is still the visitor's own)."""

    @app.middleware("http")
    async def visitor_cookie(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        res: Resources = request.app.state.resources
        secret = res.settings.cookie_secret
        vid, _, sig = request.cookies.get(VISITOR_COOKIE, "").partition(".")
        fresh = not (vid and sig and hmac.compare_digest(sig, sign(vid, secret)))
        if fresh:
            vid = uuid.uuid4().hex
        request.state.visitor_id = vid
        response = await call_next(request)
        if fresh:
            response.set_cookie(
                VISITOR_COOKIE,
                f"{vid}.{sign(vid, secret)}",
                max_age=COOKIE_MAX_AGE,
                httponly=True,
                samesite="lax",
                secure=res.settings.cookie_secure,
                path="/",
            )
        return response


def visitor_id(request: Request) -> str:
    vid: str = request.state.visitor_id
    return vid


Visitor = Annotated[str, Depends(visitor_id)]


def rate_limit(request: Request, visitor: Visitor, res: Res) -> None:
    s = res.settings
    now = time.time()
    window = int(now // WINDOW_S)
    retry_after = str(int(WINDOW_S - now % WINDOW_S) + 1)
    client = request.client.host if request.client else "unknown"
    for kind, who, limit in (
        ("visitor", visitor, s.rate_limit_visitor_per_hour),
        ("ip", client, s.rate_limit_ip_per_hour),
    ):
        key = f"{s.redis_key_prefix}:rl:{kind}:{who}:{window}"
        pipe = res.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, WINDOW_S, nx=True)
        count = int(pipe.execute()[0])
        if count > limit:
            raise ApiError(
                429,
                f"too many investigations started from this {kind}; try again later",
                headers={"Retry-After": retry_after},
            )
