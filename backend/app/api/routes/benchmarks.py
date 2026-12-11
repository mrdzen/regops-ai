"""`GET /api/v1/benchmarks`: the published eval4 summary, as `regops evaluate --score` generated it (read-only)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter

from ..deps import Res
from ..errors import ERROR_RESPONSES, ApiError

router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)


@router.get("/benchmarks")
def benchmarks(res: Res) -> dict[str, Any]:
    path = res.settings.benchmark_summary
    if not path.exists():
        raise ApiError(404, "no published benchmark")
    summary: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return summary
