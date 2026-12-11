"""`GET /health`: the process answers, and the database and Redis are reachable."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from ..deps import Res

router = APIRouter()


@router.get("/health")
def health(res: Res) -> JSONResponse:
    checks: dict[str, str] = {}
    try:
        with res.engine.connect() as c:
            c.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:  # noqa: BLE001 - reported, not raised: health must answer
        checks["database"] = f"error: {type(e).__name__}"
    try:
        res.redis.ping()
        checks["redis"] = "ok"
    except Exception as e:  # noqa: BLE001
        checks["redis"] = f"error: {type(e).__name__}"
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse({"status": "ok" if ok else "degraded", **checks}, status_code=200 if ok else 503)
