"""`GET /health`: the process answers, and the database and Redis are reachable (200), or one is not (503)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import text

from ..deps import Res

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: str
    redis: str


@router.get("/health", responses={503: {"model": Health, "description": "The database or Redis is unreachable"}})
def check(res: Res, response: Response) -> Health:
    def probe(fn: Callable[[], Any]) -> str:
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - reported, not raised: health must answer
            return f"error: {type(e).__name__}"
        return "ok"

    def database() -> None:
        with res.engine.connect() as c:
            c.execute(text("SELECT 1"))

    db, redis = probe(database), probe(res.redis.ping)
    ok = db == redis == "ok"
    if not ok:
        response.status_code = 503
    return Health(status="ok" if ok else "degraded", database=db, redis=redis)
