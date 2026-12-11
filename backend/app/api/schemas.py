"""Request and response bodies of the API (SPEC-005). Money is `Decimal`, serialised as a string; statuses are the
pipeline's own six result statuses plus a separate execution status (Q8)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ResultStatus = Literal[
    "confirmed_correction",
    "candidate_discrepancy",
    "no_correction_found",
    "not_comparable",
    "insufficient_evidence",
    "error",
]
ExecutionStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class CreateInvestigation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")


class InvestigationOut(BaseModel):
    """A run as the UI sees it. A technical failure shows as `execution_status = failed` with no result status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: str
    is_replay: bool
    execution_status: ExecutionStatus
    result_status: ResultStatus | None
    cancel_requested: bool
    attempts: int
    cost_usd: Decimal | None
    model_label: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class RunEventOut(BaseModel):
    """One finished step of a run: the graph node, what it did (an allowlisted summary, no model text) and the run's
    counters after it."""

    model_config = ConfigDict(from_attributes=True)

    seq: int
    node: str
    summary: dict[str, Any]
    counters: dict[str, Any]
    created_at: datetime


class InvestigationList(BaseModel):
    items: list[InvestigationOut]


class CaseInputs(BaseModel):
    """The public inputs of a catalog case, as the UI shows them."""

    cik: str
    concept_hint: str
    period: dict[str, Any]
    unit: str
    as_of: str


class DemoCase(BaseModel):
    case_id: str
    title: str
    description: str
    inputs: CaseInputs
    replay_run_id: uuid.UUID | None


class DemoCaseList(BaseModel):
    items: list[DemoCase]


class Report(BaseModel):
    """The agent report, stored as the agent wrote it, checked at the boundary. `extra="forbid"` makes a change of
    the report's shape fail the API tests instead of passing through unseen."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    run_id: str
    run_mode: Literal["live", "offline"]
    as_of: str
    as_of_convention: str
    strategy: Literal["deterministic", "adaptive_agent"]
    routing: Literal["deterministic", "adaptive_agent"]
    routing_reason: str
    goal: Literal["confirm_and_explain", "explain_only", "none"]
    baseline_status: ResultStatus
    status: ResultStatus
    status_changed_by: str | None
    comparison_id: str | None
    comparison: dict[str, Any]
    confirming_evidence_ids: list[str]
    limitations: list[str]
    stop_reason: str | None
    stop_detail: str | None
    cause: dict[str, Any]
    evidence: list[dict[str, Any]]
    agent: dict[str, Any]
    versions: dict[str, str]
    duration_s: float | None
    resumed: bool


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorOut(BaseModel):
    error: ErrorBody
