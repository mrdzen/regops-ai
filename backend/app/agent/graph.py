"""Strategy C: the LangGraph investigation loop on top of baseline A (SPEC-002).

    baseline -> route -> plan -> act -> verify -> (plan | report) -> final_gate -> persist
                  \\-> final_gate (deterministic path, no model call)

- `baseline` calls `investigate.baseline`, the same function strategy A runs.
- `route`: baseline `insufficient_evidence` -> confirm_and_explain; `confirmed_correction` -> explain_only (status
  locked); `no_correction_found` / `not_comparable` -> deterministic path, unless `force_agent` (then explain_only).
- `plan` is the only node where the model chooses actions; `act` runs them through `tools.call_tool`.
- `verify` re-runs the unchanged `investigate.decide` on baseline + agent evidence for confirm_and_explain; the
  result must be the baseline status or `confirmed_correction`, anything else is a bug and raises.
- `report` asks the model for cited claims through the `submit_report` tool; `final_gate` keeps only claims whose
  every citation is a registered block filed <= as_of with a local locator. A kept claim is `quoted` when code
  finds its verbatim quote (20 to 300 characters, normalised) in one cited passage, else `cited_unverified`; the
  cause label is `quoted` when every kept claim is, `cited_unverified` when any is not, `unknown` with none kept
  (SPEC-003). The quote shows the words are in the source, not that they support the claim; never `supported`.
- Budgets are checked before every model and tool call; on a limit the loop stops with the reason and the report
  keeps the status `decide` gave.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Checkpointer
from pydantic import ValidationError

from ..pipeline.chat_model import estimate_tokens, model_name, usage_tokens
from ..pipeline.investigate import AS_OF_CONVENTION, baseline, confirming_sources, decide
from ..pipeline.models import Case, Evidence
from ..pipeline.retrieve_evidence import invalid_citations
from ..pipeline.sec_client import SecClient, write_atomic
from .budget import (
    Counters,
    Limits,
    Prices,
    charge_model_call,
    check_model_call,
    check_tool_call,
    new_counters,
    public_counters,
)
from .events import OnStep, Step
from .prompts import (
    PLAN_SYSTEM,
    PROMPT_VERSION,
    QUOTE_MAX_CHARS,
    QUOTE_MIN_CHARS,
    REPORT_SYSTEM,
    SUBMIT_REPORT_SPEC,
    TOOL_SPECS,
    ReportDraft,
    dumps,
)
from .state import InvestigationState
from .tools import AGENT_SEC_REQUEST_LIMIT, DocCache, ToolContext, ToolResult, call_tool, filing_row, visible_filings

GRAPH_VERSION = "spec-003-v1"
TOOL_MESSAGE_CHARS = 6_000
CONTEXT_EXCERPT_CHARS = 200
NO_PROGRESS_CYCLES = 2
CONTEXT_FILINGS = 40  # earliest visible filings shown up front; list_filings pages the rest
REPORT_CONTEXT_CHARS = 24_000


@dataclass
class Runtime:
    """Everything a node needs that is not data: rebuilt for every process, never checkpointed."""

    client: SecClient
    model: BaseChatModel
    mode: str = "offline"
    out_dir: Path = Path("benchmarks/dev/results/agent")
    limits: Limits = field(default_factory=Limits)
    prices: Prices = field(default_factory=Prices.from_env)
    clock: Callable[[], float] = time.time
    baseline_fn: Callable[..., dict[str, Any]] = baseline
    model_label: str = "live"
    doc_caches: dict[str, DocCache] = field(default_factory=dict)  # by run_id: documents read in earlier cycles
    # by run_id, only while `run_agent` runs: (clock at this invocation's start, whether it resumes a checkpoint)
    invocations: dict[str, tuple[float, bool]] = field(default_factory=dict)


# --- helpers --------------------------------------------------------------------------------------------------------


def _chars(messages: list[BaseMessage]) -> int:
    return sum(len(str(m.content)) + len(dumps(getattr(m, "tool_calls", None) or "")) for m in messages)


def request_tokens(messages: list[BaseMessage], tools: list[dict[str, Any]]) -> int:
    """Input tokens of one call: the messages plus the bound tool schemas, which the provider bills as input too."""
    return estimate_tokens(_chars(messages) + (len(dumps(tools)) if tools else 0))


def report_path(out_dir: Path, case_id: str, mode: str, model_label: str) -> Path:
    """`<case_id>.<mode>.json` for the live model, `<case_id>.<mode>.<label>.json` for any other (never overwrite)."""
    variant = "" if model_label == "live" else f".{model_label}"
    return out_dir / f"{case_id}.{mode}{variant}.json"


def _registry(state: InvestigationState) -> list[Evidence]:
    return list(state.get("baseline_evidence", [])) + list(state.get("agent_evidence", []))


def _fact_summary(f: Any) -> dict[str, Any] | None:
    if f is None:
        return None
    return {
        "value": str(f.value),
        "concept": f.concept,
        "accession": f.source.accession,
        "form": f.source.form,
        "filed": f.source.filed,
    }


def _pair_summary(cmp: Any, delta_key: str) -> dict[str, Any]:
    return {
        "original": _fact_summary(cmp.original),
        "revised": _fact_summary(cmp.revised),
        delta_key: None if cmp.delta is None else str(cmp.delta),
    }


def _confirming_sources(state: InvestigationState) -> list[str]:
    """Accessions whose passages the unchanged `confirming_evidence` rule can accept (told to the model)."""
    return sorted(confirming_sources(state["comparison"], state["filings"], state["case"]))


def plan_context(state: InvestigationState, limits: Limits) -> str:
    case, cmp = state["case"], state["comparison"]
    goal = state["goal"]
    task = (
        "Find a passage that discloses a correction of THIS line for THIS period. Only passages from these "
        f"filings can change the outcome: {_confirming_sources(state)}. A passage counts when it names the line "
        f"({case['concept_hint']}), the period end date and the correction, or when it is a correction table for "
        "the period end date whose row reads the previous value, the adjustment and the restated value in that "
        "order under a before/after header (the row label may name the line differently)."
        if goal == "confirm_and_explain"
        else "The status is final. Find passages that explain the cause of the change for this line and period."
    )
    ev = [
        {"evidence_id": e.evidence_id, "section": e.section, "excerpt": e.text[:CONTEXT_EXCERPT_CHARS]}
        for e in state["baseline_evidence"]
    ]
    visible = visible_filings(case, state["filings"]).values()
    rows = [filing_row(f) for f in sorted(visible, key=lambda f: (f["filed"], f["accession"]))]
    ctx = {
        "case": {k: case[k] for k in ("case_id", "concept_hint", "period", "unit", "as_of")},
        "baseline_status": state["baseline_status"],
        "baseline_limitations": state["baseline_limitations"],
        "comparison": {
            "status": cmp.status,
            "reason": cmp.reason,
            **_pair_summary(cmp, "delta_revised_minus_original"),
            "pair_label": cmp.pair_label,
        },
        "task": task,
        "visible_filings": rows[:CONTEXT_FILINGS],
        "visible_filings_truncated": len(rows) > CONTEXT_FILINGS,
        "evidence_already_registered": ev,
        "budget": {
            "cycles": limits.max_cycles,
            "tool_calls": limits.max_tool_calls,
            "sec_requests": f"{AGENT_SEC_REQUEST_LIMIT} network requests (cached documents are free)",
        },
    }
    return dumps(ctx)


def report_context(state: InvestigationState) -> str:
    cmp, case = state["comparison"], state["case"]
    out: dict[str, Any] = {
        "COMPARISON": {
            "case": {k: case[k] for k in ("concept_hint", "period", "as_of")},
            "status": state["status"],
            "reason": cmp.reason,
            **_pair_summary(cmp, "delta_revised_minus_original"),
        },
        "EVIDENCE": [],
        "evidence_omitted": 0,
    }
    # The agent's own passages first: they are the ones that can move the status. Whole items only, so the
    # context stays valid JSON; what does not fit is counted, never cut mid-text.
    registry = list(state.get("agent_evidence", [])) + list(state.get("baseline_evidence", []))
    out["EVIDENCE"] = [
        {"evidence_id": e.evidence_id, "accession": e.accession, "filed": e.filed, "section": e.section, "text": e.text}
        for e in registry
    ]
    while len(text := dumps(out)) > REPORT_CONTEXT_CHARS and out["EVIDENCE"]:
        out["EVIDENCE"].pop()
        out["evidence_omitted"] += 1
    return text


QUOTE_CHARS = str.maketrans(
    {
        **dict.fromkeys("\u2018\u2019\u201a\u201b", "'"),  # typographic single quotes and apostrophes
        **dict.fromkeys("\u201c\u201d\u201e\u201f", '"'),  # typographic double quotes
        **dict.fromkeys("\u2011\u2013\u2014\u2212", "-"),  # non-breaking hyphen, en and em dash, minus sign
        "\u2026": "...",
    }
)
# the block splitter joins cells with spaces, so "(38,001,987" is stored as "( 38,001,987"; it also drops ")"
# cells, so a quote that closes the bracket, "(38,001,987)", stays not_found (a safe miss)
BRACKET_SPACE = re.compile(r"\(\s+|\s+\)")


def normalise_text(text: str) -> str:
    """Quote-check normalisation, applied to quote and passage alike: typographic quotes and apostrophes to plain
    ones, non-breaking hyphens, en and em dashes and the minus sign to '-', the ellipsis character to '...',
    whitespace runs to one space and no space inside brackets."""
    flat = " ".join(text.translate(QUOTE_CHARS).split())
    return BRACKET_SPACE.sub(lambda m: m.group().strip(), flat)


def quote_check(quote: object, cited: list[Evidence]) -> str:
    """-> 'quoted', or why not: 'missing', 'too_short', 'too_long', 'not_found' (not a substring of one cited
    passage after `normalise_text`)."""
    if not isinstance(quote, str) or not quote.strip():
        return "missing"
    q = normalise_text(quote)
    if len(q) < QUOTE_MIN_CHARS:
        return "too_short"
    if len(q) > QUOTE_MAX_CHARS:
        return "too_long"
    return "quoted" if any(q in normalise_text(e.text) for e in cited) else "not_found"


def gate_claims(
    claims: list[dict[str, Any]], registry: list[Evidence], as_of: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """-> (kept, removed). A claim is kept only if it cites at least one id and every cited id is a registered block
    filed <= as_of with a local block locator (`retrieve_evidence.invalid_citations`). Each kept claim gets `support`:
    `quoted` when its quote is found in one cited passage (`quote_check`), else `cited_unverified` with `quote` set
    to None, the reason in `quote_check` and the model's text kept in `rejected_quote` for review."""
    reg = {e.evidence_id: e for e in registry}
    kept, removed = [], []
    for c in claims:
        ids = c.get("evidence_ids") or []
        bad = invalid_citations(ids, reg, as_of)
        if not ids:
            removed.append({**c, "removed_because": "no citation"})
        elif bad:
            removed.append({**c, "removed_because": f"invalid citations {bad}"})
        else:
            check = quote_check(c.get("quote"), [reg[i] for i in ids])
            if check == "quoted":
                kept.append({**c, "support": "quoted"})
            else:
                kept.append(
                    {
                        **c,
                        "quote": None,
                        "rejected_quote": c.get("quote"),
                        "support": "cited_unverified",
                        "quote_check": check,
                    }
                )
    return kept, removed


def cause_label(kept: list[dict[str, Any]]) -> str:
    """`quoted` when every kept claim is quoted, `cited_unverified` when any is not, `unknown` with no kept claim."""
    if not kept:
        return "unknown"
    return "quoted" if all(c.get("support") == "quoted" for c in kept) else "cited_unverified"


# --- graph ----------------------------------------------------------------------------------------------------------


def build_graph(rt: Runtime) -> StateGraph[InvestigationState]:
    limits, prices = rt.limits, rt.prices
    planner = rt.model.bind_tools(TOOL_SPECS)
    reporter = rt.model.bind_tools([SUBMIT_REPORT_SPEC], tool_choice="submit_report")

    def stop(reason: str, detail: str) -> dict[str, Any]:
        return {"stop_reason": reason, "stop_detail": detail}

    def budget_stop(detail: str) -> dict[str, Any]:
        return stop("timeout" if detail.startswith("max_seconds") else "budget_exhausted", detail)

    def n_baseline(state: InvestigationState) -> dict[str, Any]:
        b = rt.baseline_fn(state["case"], rt.client)
        return {
            "facts": b["facts"],
            "filings": b["filings"],
            "former_names": b["former_names"],
            "comparison": b["comparison"],
            "baseline_evidence": b["evidence"],
            "baseline_status": b["status"],
            "baseline_limitations": b["limitations"],
            "status": b["status"],
            "limitations": list(b["limitations"]),
            "confirming_evidence_ids": list(b["confirming_evidence_ids"]),
            "status_changed_by": None,
            "messages": [],
            "agent_evidence": [],
            "seen_ids": [e.evidence_id for e in b["evidence"]],
            "cycle_new_ids": 0,
            "empty_cycles": 0,
            "findings": [],
            "tool_log": [],
            "counters": new_counters(rt.clock()),
        }

    def n_route(state: InvestigationState) -> dict[str, Any]:
        s = state["baseline_status"]
        if s == "insufficient_evidence":
            return {"routing": "adaptive_agent", "goal": "confirm_and_explain", "routing_reason": "baseline refused"}
        if s == "confirmed_correction":
            return {"routing": "adaptive_agent", "goal": "explain_only", "routing_reason": "find the cause"}
        if state.get("force_agent"):
            return {"routing": "adaptive_agent", "goal": "explain_only", "routing_reason": f"forced; baseline {s}"}
        return {
            "routing": "deterministic",
            "goal": "none",
            "routing_reason": f"baseline {s}: new passages cannot change it; no model call",
            **stop("deterministic_path", s),
        }

    def n_plan(state: InvestigationState) -> dict[str, Any]:
        c: Counters = dict(state["counters"])  # type: ignore[assignment]
        msgs = list(state["messages"]) or [SystemMessage(PLAN_SYSTEM), HumanMessage(plan_context(state, limits))]
        if c["cycles"] >= limits.max_cycles:
            return budget_stop(f"max_cycles {limits.max_cycles}")
        est = request_tokens(msgs, TOOL_SPECS)
        if detail := check_model_call(c, limits, prices, est, rt.clock()):
            return budget_stop(detail)
        c["cycles"] += 1
        ai = planner.invoke(msgs)
        charge_model_call(c, prices, *usage_tokens(ai, est))
        msgs.append(ai)
        upd: dict[str, Any] = {"messages": msgs, "counters": c}
        if not getattr(ai, "tool_calls", None):
            upd.update(stop("model_stopped", str(ai.content)[:300]))
        return upd

    def n_act(state: InvestigationState) -> dict[str, Any]:
        c: Counters = dict(state["counters"])  # type: ignore[assignment]
        ai = state["messages"][-1]
        assert isinstance(ai, AIMessage)
        ctx = ToolContext(
            case=state["case"],
            client=rt.client,
            filings=state["filings"],
            facts=state["facts"],
            sec_requests_used=c["sec_requests"],
            cache=rt.doc_caches.setdefault(state["run_id"], DocCache()),
        )
        known = {e.evidence_id for e in _registry(state)}
        seen = list(state["seen_ids"])
        agent_ev, findings, log = list(state["agent_evidence"]), list(state["findings"]), list(state["tool_log"])
        msgs, new_ids, upd = list(state["messages"]), 0, {}
        for tc in ai.tool_calls:
            if detail := check_tool_call(c, limits, rt.clock()):
                res = ToolResult(ok=False, error="budget_exhausted", message=detail)
                upd = budget_stop(detail)
            else:
                c["tool_calls"] += 1
                res = call_tool(ctx, tc["name"], tc["args"])
            log.append({"cycle": c["cycles"], "tool": tc["name"], "args": tc["args"], "ok": res.ok, "error": res.error})
            surfaced = [h["evidence_id"] for h in res.data.get("hits", [])] + [e.evidence_id for e in res.evidence]
            for eid in surfaced:
                if eid not in seen:
                    seen.append(eid)
                    new_ids += 1
            for e in res.evidence:
                if e.evidence_id not in known:
                    known.add(e.evidence_id)
                    agent_ev.append(e)
                    findings.append({"evidence_id": e.evidence_id, "cycle": c["cycles"], "tool": "get_evidence"})
            payload = res.model_dump(exclude={"evidence"}, exclude_none=True)
            msgs.append(ToolMessage(content=dumps(payload)[:TOOL_MESSAGE_CHARS], tool_call_id=tc["id"]))
        c["sec_requests"] = ctx.sec_requests_used
        return {
            "messages": msgs,
            "counters": c,
            "agent_evidence": agent_ev,
            "findings": findings,
            "tool_log": log,
            "seen_ids": seen,
            "cycle_new_ids": new_ids,
            **upd,
        }

    def n_verify(state: InvestigationState) -> dict[str, Any]:
        empty = 0 if state["cycle_new_ids"] else state["empty_cycles"] + 1
        upd: dict[str, Any] = {"empty_cycles": empty}
        stopped = bool(state.get("stop_reason"))
        if state["goal"] == "confirm_and_explain":
            evidence = _registry(state)
            st, lim, conf = decide(
                state["comparison"], evidence, state["filings"], state["case"], state["former_names"]
            )
            base = state["baseline_status"]
            if st not in (base, "confirmed_correction"):
                raise AssertionError(f"decide moved {base} to {st}; the agent may only add evidence")
            upd.update(
                status=st,
                limitations=lim,
                confirming_evidence_ids=conf,
                status_changed_by="agent_evidence" if st != base else None,
            )
            if st != base and not stopped:
                upd.update(stop("evidence_sufficient", f"decide: {base} -> {st}"))
                stopped = True
        if not stopped and empty >= NO_PROGRESS_CYCLES:
            upd.update(stop("no_progress", f"{empty} cycles without a new evidence id"))
        return upd

    def n_report(state: InvestigationState) -> dict[str, Any]:
        c: Counters = dict(state["counters"])  # type: ignore[assignment]
        msgs: list[BaseMessage] = [SystemMessage(REPORT_SYSTEM), HumanMessage(report_context(state))]
        est = request_tokens(msgs, [SUBMIT_REPORT_SPEC])
        if detail := check_model_call(c, limits, prices, est, rt.clock()):
            return {"draft": {"note": f"no explanation: {detail}"}}
        ai = reporter.invoke(msgs)
        charge_model_call(c, prices, *usage_tokens(ai, est))
        calls = [tc for tc in getattr(ai, "tool_calls", None) or [] if tc["name"] == "submit_report"]
        if not calls:
            return {"counters": c, "draft": {"note": "model returned no report"}}
        try:
            draft = ReportDraft.model_validate(calls[0]["args"])
        except ValidationError as e:
            return {"counters": c, "draft": {"note": f"report rejected by schema: {str(e)[:300]}"}}
        return {"counters": c, "draft": draft.model_dump()}

    def n_final_gate(state: InvestigationState) -> dict[str, Any]:
        draft = state.get("draft") or {}
        kept, removed = gate_claims(draft.get("claims") or [], _registry(state), state["case"]["as_of"])
        return {
            "cause": {
                "label": cause_label(kept),
                "summary": draft.get("cause_summary") if kept else None,
                "claims": kept,
                "removed_claims": removed,
                "missing_evidence": draft.get("missing_evidence") or [],
                "model_limitations": draft.get("limitations") or [],
                "note": draft.get("note"),
            }
        }

    def n_persist(state: InvestigationState) -> dict[str, Any]:
        report = build_report(state, rt)
        started, resumed = rt.invocations.get(state["run_id"], (None, False))
        # Wall time of this invocation only (for a resumed run, the last part). It is part of the report, so it is
        # checkpointed with it: replaying a finished run returns the stored value. SPEC-004, SPEC-009.
        report["duration_s"] = None if started is None else round(rt.clock() - started, 3)
        report["resumed"] = resumed
        rt.out_dir.mkdir(parents=True, exist_ok=True)
        path = report_path(rt.out_dir, state["case"]["case_id"], rt.mode, rt.model_label)
        write_atomic(path, json.dumps(report, default=str, indent=1))
        return {"report": report}

    def after_route(state: InvestigationState) -> str:
        return "final_gate" if state["routing"] == "deterministic" else "plan"

    def after_plan(state: InvestigationState) -> str:
        return "report" if state.get("stop_reason") else "act"

    def after_verify(state: InvestigationState) -> str:
        return "report" if state.get("stop_reason") else "plan"

    g = StateGraph(InvestigationState)
    for name, fn in [
        ("baseline", n_baseline),
        ("route", n_route),
        ("plan", n_plan),
        ("act", n_act),
        ("verify", n_verify),
        ("report", n_report),
        ("final_gate", n_final_gate),
        ("persist", n_persist),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "baseline")
    g.add_edge("baseline", "route")
    g.add_conditional_edges("route", after_route, ["plan", "final_gate"])
    g.add_conditional_edges("plan", after_plan, ["act", "report"])
    g.add_edge("act", "verify")
    g.add_conditional_edges("verify", after_verify, ["plan", "report"])
    g.add_edge("report", "final_gate")
    g.add_edge("final_gate", "persist")
    g.add_edge("persist", END)
    return g


def build_report(state: InvestigationState, rt: Runtime) -> dict[str, Any]:
    cmp, case, c = state["comparison"], state["case"], state["counters"]
    registry = {e.evidence_id: e for e in _registry(state)}
    cited = {i for cl in state["cause"]["claims"] for i in cl["evidence_ids"]} | set(state["confirming_evidence_ids"])
    agent_ids = {e.evidence_id for e in state["agent_evidence"]}
    used = [e for i, e in registry.items() if i in cited or i in agent_ids]
    limitations = list(state["limitations"])
    if state["status_changed_by"]:
        limitations.append(
            f"status changed from {state['baseline_status']} by passages the agent registered: "
            f"{state['confirming_evidence_ids']}"
        )
    return {
        "case_id": case["case_id"],
        "run_id": state["run_id"],
        "run_mode": rt.mode,
        "as_of": case["as_of"],
        "as_of_convention": AS_OF_CONVENTION,
        "strategy": state["routing"],
        "routing": state["routing"],
        "routing_reason": state["routing_reason"],
        "goal": state["goal"],
        "baseline_status": state["baseline_status"],
        "status": state["status"],
        "status_changed_by": state["status_changed_by"],
        "comparison_id": cmp.comparison_id,
        "comparison": {
            "status": cmp.status,
            "reason": cmp.reason,
            **_pair_summary(cmp, "delta"),
            "pair_label": cmp.pair_label,
        },
        "confirming_evidence_ids": state["confirming_evidence_ids"],
        "limitations": limitations,
        "stop_reason": state.get("stop_reason"),
        "stop_detail": state.get("stop_detail"),
        "cause": state["cause"],
        "evidence": [e.model_dump() for e in used],
        "agent": {
            **public_counters(c),
            "prices_known": rt.prices.known,
            "model_calls_made": state["routing"] != "deterministic",
            "findings": state["findings"],
            "tool_log": state["tool_log"],
        },
        "versions": {
            "graph": GRAPH_VERSION,
            "prompt": PROMPT_VERSION,
            "model": model_name(rt.model),
            "model_label": rt.model_label,
        },
    }


class RunCancelled(Exception):
    """Raised by `run_agent` when its `on_step` callback asks to stop; the steps finished so far stay checkpointed."""


def _drive(app: Any, start: InvestigationState | None, cfg: RunnableConfig, on_step: OnStep | None) -> dict[str, Any]:
    """Run the compiled graph to its end and return the final state. Without `on_step` this is `invoke`. With it the
    same graph runs through `stream`: each node's update is followed by the checkpoint that records it, whose step
    number is the node's sequence number in the run (it continues across a resume) and whose values carry the
    counters after the node."""
    if on_step is None:
        return dict(app.invoke(start, cfg))
    pending: tuple[str, dict[str, Any]] | None = None
    values: dict[str, Any] | None = None
    for mode, chunk in app.stream(start, cfg, stream_mode=["updates", "checkpoints"]):
        if mode == "updates":
            node, update = next(iter(chunk.items()))
            pending = (node, dict(update or {}))
            continue
        values = chunk["values"]
        if pending is not None:
            node, update = pending
            pending = None
            # `baseline`, the first node, sets the counters, so every step carries all of them: the API's event
            # model (`api.schemas.Counters`) refuses a partial set.
            counters = public_counters(values["counters"])
            if not on_step(Step(int(chunk["metadata"]["step"]), node, update, counters)):
                raise RunCancelled(f"stopped after {node}")
    return dict(values if values is not None else app.get_state(cfg).values)


def run_agent(
    case: Case,
    rt: Runtime,
    *,
    run_id: str | None = None,
    force_agent: bool = False,
    checkpointer: Checkpointer = None,
    on_step: OnStep | None = None,
) -> dict[str, Any]:
    """Run one investigation to the end and return its report (also written to `rt.out_dir`).

    With a checkpointer, `run_id` is the thread id: a run with no checkpoint starts fresh; an unfinished one resumes
    from its last completed node (completed nodes, model calls included, are not repeated); a finished one returns
    its stored report without running anything. A `run_id` is bound to its case and `force_agent`.
    The time budget counts wall time from the run's start, so a run resumed after a long gap stops with `timeout`
    at its next budget check and still writes its report. `on_step` (needs a checkpointer) is called after every
    finished node; see `OnStep` and `_drive`."""
    if on_step is not None and checkpointer is None:
        raise ValueError("on_step needs a checkpointer: event numbers are checkpoint steps")
    rid = run_id or f"{case['case_id']}-{uuid.uuid4().hex[:12]}"
    app = build_graph(rt).compile(checkpointer=checkpointer)
    cfg: RunnableConfig = {"configurable": {"thread_id": rid}, "recursion_limit": 100}
    started = rt.clock()
    snap = app.get_state(cfg) if checkpointer is not None else None
    rt.invocations[rid] = (started, bool(snap and snap.values and snap.next))
    try:
        if snap is not None and snap.values:
            stored: dict[str, Any] = snap.values
            if stored["case"] != case:
                raise ValueError(f"run_id {rid} belongs to another case ({stored['case']['case_id']})")
            if bool(stored.get("force_agent")) != force_agent:
                raise ValueError(f"run_id {rid} was started with force_agent={bool(stored.get('force_agent'))}")
            if not snap.next:
                return dict(stored["report"])
            return dict(_drive(app, None, cfg, on_step)["report"])
        start: InvestigationState = {"run_id": rid, "case": case, "force_agent": force_agent}
        return dict(_drive(app, start, cfg, on_step)["report"])
    finally:
        rt.invocations.pop(rid, None)
