"""Request and response bodies of the API (SPEC-005). Money is `Decimal`, serialised as a string; statuses are the
pipeline's own six result statuses plus a separate execution status (Q8)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..db.models import ExecutionStatus

ResultStatus = Literal[
    "confirmed_correction",
    "candidate_discrepancy",
    "no_correction_found",
    "not_comparable",
    "insufficient_evidence",
    "error",
]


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


class Counters(BaseModel):
    """The public budget counters of a run (`agent.budget.public_counters`); cost is a decimal string."""

    model_config = ConfigDict(extra="forbid")

    cycles: int
    tool_calls: int
    sec_requests: int
    input_tokens: int
    output_tokens: int
    cost_usd: str


class RunEventOut(BaseModel):
    """One finished step of a run: the graph node, what it did (an allowlisted summary, no model text) and the run's
    counters after it. The summary's shape depends on the node (`agent.events.summarize`), so it stays an object."""

    model_config = ConfigDict(from_attributes=True)

    seq: int
    node: str
    summary: dict[str, Any]
    counters: Counters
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


# --- the agent report (`agent.graph.build_report`), typed at the API boundary (SPEC-006) ------------------------------
# These models describe what the agent wrote; nothing is parsed or re-serialised, so money stays the decimal string it
# was stored as. `extra="forbid"` makes a change of the report's shape fail the API tests instead of passing unseen.


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FactSummary(_Strict):
    """One side of the comparison: the fact's value (a decimal string) and the filing it came from."""

    value: str
    concept: str
    accession: str
    form: str
    filed: str


class Comparison(_Strict):
    """Baseline A's comparison of the original and the revised fact (E3), as the decision used it."""

    status: ResultStatus
    reason: str
    original: FactSummary | None
    revised: FactSummary | None
    delta: str | None
    pair_label: Literal["independent", "correction_table_only", "n/a"]


class Claim(_Strict):
    """A cause claim kept by the citation gate (`agent.graph.gate_claims`). `quoted` when code found its quote in a
    cited passage; otherwise `cited_unverified`, with `quote` set to None, the reason in `quote_check` and the
    model's text in `rejected_quote` (both keys exist only on such a claim)."""

    statement: str
    evidence_ids: list[str]
    quote: str | None
    support: Literal["quoted", "cited_unverified"]
    quote_check: Literal["missing", "too_short", "too_long", "not_found"] | None = None
    rejected_quote: str | None = None


class RemovedClaim(_Strict):
    """A claim the citation gate removed: the model's claim and why (no citation, or invalid citations)."""

    statement: str
    evidence_ids: list[str]
    quote: str | None
    removed_because: str


class Cause(_Strict):
    label: Literal["quoted", "cited_unverified", "unknown"]
    summary: str | None
    claims: list[Claim]
    removed_claims: list[RemovedClaim]
    missing_evidence: list[str]
    model_limitations: list[str]
    note: str | None


class EvidenceOut(_Strict):
    """A registered passage: where it is (accession, section, locator, SEC URL), when it was filed, its text and the
    sha256 of the document it was cut from."""

    evidence_id: str
    accession: str
    url: str
    filed: str
    section: str
    locator: str
    text: str
    sha256: str


class Finding(_Strict):
    evidence_id: str
    cycle: int
    tool: str


class ToolCall(_Strict):
    """One tool call of the agent: the arguments the model gave (checked by the tool, not here) and the outcome."""

    cycle: int
    tool: str
    args: dict[str, Any]
    ok: bool
    error: str | None


class AgentInfo(Counters):
    prices_known: bool
    model_calls_made: bool
    findings: list[Finding]
    tool_log: list[ToolCall]


class Versions(_Strict):
    graph: str
    prompt: str
    model: str
    model_label: str


StopReason = Literal[
    "deterministic_path", "evidence_sufficient", "no_progress", "model_stopped", "budget_exhausted", "timeout"
]


class Report(_Strict):
    """The agent report, stored as the agent wrote it, checked at the boundary. The report route returns only the
    keys the stored report has (`response_model_exclude_unset`), so the optional claim keys never appear as null."""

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
    status_changed_by: Literal["agent_evidence"] | None
    comparison_id: str | None
    comparison: Comparison
    confirming_evidence_ids: list[str]
    limitations: list[str]
    stop_reason: StopReason | None
    stop_detail: str | None
    cause: Cause
    evidence: list[EvidenceOut]
    agent: AgentInfo
    versions: Versions
    duration_s: float | None
    resumed: bool


# --- the published benchmark summary (`benchmarks/eval4/summary.json`) -------------------------------------------
# Only the parts the UI reads are typed; every other key is passed through unchanged (`extra="allow"`).


class _Open(BaseModel):
    model_config = ConfigDict(extra="allow")


class DurationStats(_Open):
    n: int
    median: float | None
    p95: float | None


class RunMetrics(_Open):
    agent_routed: int
    cost_usd: str | None
    input_tokens: int | None
    output_tokens: int | None
    tool_calls: int | None
    sec_requests: int | None
    duration_s: DurationStats | None
    n_resumed: int


class RunScore(_Open):
    n: int
    correct: int
    safe_miss: int
    wrong: int
    error: int
    exact: int
    within_tolerance: int
    insufficient_evidence: int
    metrics: RunMetrics


class BaselineDiff(_Open):
    gained: list[str]
    lost: list[str]
    new_wrong: list[str]


class AdrThreshold(_Open):
    n: int
    insufficient_evidence: int
    false_confirmations: list[str]
    triggered: bool


class Criterion(_Open):
    verdict: str
    cases: list[str]
    new_wrong: list[str]


class BenchmarkSummary(_Open):
    baseline: str
    expected_confirmed: int
    strategies: dict[str, list[str]]
    runs: dict[str, RunScore]
    against_baseline: dict[str, BaselineDiff]
    adr_threshold: AdrThreshold
    criterion: Criterion
