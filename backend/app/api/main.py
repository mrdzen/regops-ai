"""The FastAPI application factory (SPEC-005). Run it with `regops serve` (uvicorn, factory mode).

The factory refuses to build the app without `cookie_secret` (it signs the session cookie), `database_url` or
`redis_url`. The lifespan builds the shared resources at start-up from `Settings` (the catalog, the database engine,
the Redis client) and yields them as lifespan state, which Starlette hands to every request as
`request.state.resources`; it refuses to start with a catalog that does not load.
`enqueue` is how a new run reaches the worker; the default sends it to the Celery queue by task name.

Every route has a tag, and its OpenAPI operation id is `<tag>-<function name>` (`investigations-create`), so a
client generated from the schema gets readable method names.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypedDict

from fastapi import FastAPI
from fastapi.routing import APIRoute
from redis import Redis
from starlette.middleware.sessions import SessionMiddleware

from ..config import Settings, get_settings
from ..db.session import make_engine, make_sessionmaker
from ..services.catalog import load_catalog
from ..services.investigations import Enqueue
from ..worker.celery_app import enqueue as celery_enqueue
from . import errors, openapi
from .deps import COOKIE_MAX_AGE, VISITOR_COOKIE, Resources
from .routes import benchmarks, demo, events, health, investigations

# A Redis call that takes longer fails instead of holding a request (and its thread) for good.
REDIS_TIMEOUT_S = 2.0


class State(TypedDict):
    resources: Resources


def operation_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}" if route.tags else route.name


def create_app(settings: Settings | None = None, *, enqueue: Enqueue | None = None) -> FastAPI:
    s = settings or get_settings()
    missing = [n for n in ("cookie_secret", "database_url", "redis_url") if not getattr(s, n).strip()]
    if missing:
        raise RuntimeError(f"the API needs these settings: {', '.join(m.upper() for m in missing)}")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[State]:
        catalog = load_catalog(s.catalog_file)
        engine = make_engine(s.database_url)
        redis = Redis.from_url(s.redis_url, socket_timeout=REDIS_TIMEOUT_S, socket_connect_timeout=REDIS_TIMEOUT_S)
        try:
            yield {
                "resources": Resources(
                    settings=s,
                    engine=engine,
                    sessions=make_sessionmaker(engine),
                    redis=redis,
                    catalog=catalog,
                    enqueue=enqueue or celery_enqueue,
                )
            }
        finally:
            redis.close()
            engine.dispose()

    app = FastAPI(title="RegOps AI", version="0.1.0", lifespan=lifespan, generate_unique_id_function=operation_id)
    errors.install(app)
    openapi.install(app)
    app.add_middleware(
        SessionMiddleware,
        secret_key=s.cookie_secret,
        session_cookie=VISITOR_COOKIE,
        max_age=COOKIE_MAX_AGE,
        same_site="lax",
        https_only=s.cookie_secure,
    )
    for module in (health, demo, investigations, events, benchmarks):
        app.include_router(module.router)
    return app
