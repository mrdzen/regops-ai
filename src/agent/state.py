"""Typed state of one agent investigation (SPEC-002). Data only: the SEC client, the model and the clock live in
`graph.Runtime`, so a checkpoint can be restored in a new process."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from langchain_core.messages import BaseMessage

from ..models import Case, Comparison, Evidence, FilingRow, FinancialFact
from .budget import Counters

Routing = Literal["deterministic", "adaptive_agent"]
Goal = Literal["confirm_and_explain", "explain_only", "none"]
StopReason = Literal[
    "evidence_sufficient", "model_stopped", "budget_exhausted", "no_progress", "timeout", "deterministic_path"
]


class InvestigationState(TypedDict, total=False):
    run_id: str
    case: Case
    force_agent: bool
    # baseline A, as `investigate.baseline` returned it
    facts: list[FinancialFact]
    filings: list[FilingRow]
    former_names: list[dict[str, Any]]
    comparison: Comparison
    baseline_evidence: list[Evidence]
    baseline_status: str
    baseline_limitations: list[str]
    baseline_confirming: list[str]
    # routing
    routing: Routing
    routing_reason: str
    goal: Goal
    # the loop
    messages: list[BaseMessage]
    agent_evidence: list[Evidence]  # registered by get_evidence, de-duplicated against the baseline registry
    seen_ids: list[str]  # evidence ids surfaced so far (search hits and registered blocks), for progress detection
    cycle_new_ids: int
    empty_cycles: int
    findings: list[dict[str, Any]]  # {evidence_id, cycle, tool}
    tool_log: list[dict[str, Any]]
    counters: Counters
    stop_reason: StopReason
    stop_detail: str
    # decision after the loop (only `decide` writes these)
    status: str
    limitations: list[str]
    confirming_evidence_ids: list[str]
    status_changed_by: str | None
    # explanation
    draft: dict[str, Any]
    cause: dict[str, Any]
    report: dict[str, Any]
