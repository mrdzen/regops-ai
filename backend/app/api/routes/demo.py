"""`GET /api/v1/demo-cases`: the catalog of cases a visitor may run, each with its replay run if one is seeded."""

from __future__ import annotations

from fastapi import APIRouter

from ..deps import Res
from ..errors import ERROR_RESPONSES
from ..schemas import CaseInputs, DemoCase, DemoCaseList

router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)


@router.get("/demo-cases")
def demo_cases(res: Res) -> DemoCaseList:
    return DemoCaseList(
        items=[
            DemoCase(
                case_id=e.case_id,
                title=e.title,
                description=e.description,
                inputs=CaseInputs.model_validate(dict(e.case)),
                replay_run_id=e.replay_run_id,
            )
            for e in res.catalog.values()
        ]
    )
