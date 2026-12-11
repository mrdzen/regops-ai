"""`GET /api/v1/benchmarks`: the published eval4 summary, as `regops evaluate --score` generated it (read-only). The
parts the UI reads are typed (`BenchmarkSummary`); every other key is passed through unchanged."""

from __future__ import annotations

import json

from fastapi import APIRouter
from pydantic import ValidationError

from ..deps import Res
from ..errors import ApiError, responses
from ..schemas import BenchmarkSummary

router = APIRouter(prefix="/api/v1", tags=["benchmarks"])


@router.get("/benchmarks", responses=responses(404, 500))
def summary(res: Res) -> BenchmarkSummary:
    path = res.settings.benchmark_summary
    if not path.exists():
        raise ApiError(404, "no published benchmark")
    try:
        return BenchmarkSummary.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except ValidationError:
        # A file of another shape is a server fault, answered in the error shape and never in part.
        raise ApiError(500, "the published benchmark has an unexpected shape") from None
