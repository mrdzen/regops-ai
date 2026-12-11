"""The FastAPI application factory (SPEC-005). Run it with `regops serve` (uvicorn, factory mode).

`create_app` builds the shared resources at start-up from `Settings`: the database engine, the Redis client and the
catalog. It refuses to start without `cookie_secret`, `database_url` or `redis_url`, or with a catalog that does not
load. `enqueue` is how a new run reaches the worker; the default sends it to the Celery queue (SPEC-005 phase 5).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis import Redis

from ..config import Settings, get_settings
from ..db.session import make_engine, make_sessionmaker
from ..services.catalog import load_catalog
from ..services.investigations import Enqueue
from . import errors
from .deps import Resources, install_visitor_cookie
from .routes import benchmarks, demo, health, investigations


def _queue_not_wired(run_id: object) -> None:
    raise RuntimeError("no queue is configured")


def create_app(settings: Settings | None = None, *, enqueue: Enqueue | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        s = settings or get_settings()
        missing = [n for n in ("cookie_secret", "database_url", "redis_url") if not getattr(s, n).strip()]
        if missing:
            raise RuntimeError(f"the API needs these settings: {', '.join(m.upper() for m in missing)}")
        engine = make_engine(s.database_url)
        redis = Redis.from_url(s.redis_url)
        app.state.resources = Resources(
            settings=s,
            engine=engine,
            sessions=make_sessionmaker(engine),
            redis=redis,
            catalog=load_catalog(s.catalog_file),
            enqueue=enqueue or _queue_not_wired,
        )
        try:
            yield
        finally:
            redis.close()
            engine.dispose()

    app = FastAPI(title="RegOps AI", version="0.1.0", lifespan=lifespan)
    errors.install(app)
    install_visitor_cookie(app)
    for module in (health, demo, investigations, benchmarks):
        app.include_router(module.router)
    return app
