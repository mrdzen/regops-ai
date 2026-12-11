"""`regops serve` (the HTTP API under uvicorn) and `regops worker` (the Celery worker). Both log through
`app.logs`."""

from __future__ import annotations

from typing import Annotated

import typer


def serve(
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port")] = 8000,
    reload: Annotated[bool, typer.Option("--reload", help="Restart on code changes (development).")] = False,
) -> None:
    """The HTTP API (uvicorn), logging through app.logs."""
    import uvicorn

    from ..logs import LOGGING

    uvicorn.run("app.api.main:create_app", factory=True, host=host, port=port, reload=reload, log_config=LOGGING)


def worker(ctx: typer.Context) -> None:
    """The Celery worker that runs queued investigations one at a time; extra options go to Celery."""
    from ..worker.tasks import celery_app

    celery_app.worker_main(["worker", "--loglevel=INFO", *ctx.args])  # concurrency 1 is in the Celery config
