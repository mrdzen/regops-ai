"""`GET /api/v1/benchmarks`: the published eval4 summary, as `regops evaluate --score` generated it (read-only)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter

from ..deps import Res
from ..errors import ApiError, responses

router = APIRouter(prefix="/api/v1", tags=["benchmarks"])


@router.get("/benchmarks", responses=responses(404))
def summary(res: Res) -> dict[str, Any]:
    path = res.settings.benchmark_summary
    if not path.exists():
        raise ApiError(404, "no published benchmark")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data
