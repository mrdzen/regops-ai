"""SPEC-002 phase 4.3: prompt and context fixes from live batch 1 (over-long search terms, guessed accessions, block
numbers taken from another document). The model is told the limits and the visible filings up front; the tools
still refuse anything else."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.agent.fake import ScriptedChatModel
from app.agent.graph import CONTEXT_FILINGS, run_agent
from app.agent.prompts import PLAN_SYSTEM, QUOTE_MAX_CHARS, QUOTE_MIN_CHARS, REPORT_SYSTEM, TOOL_SPECS
from app.agent.tools import MAX_TERM_CHARS, MAX_TERMS
from app.pipeline.models import Case
from tests.test_agent_graph import GRAPH_FILINGS, discrepancy, fake_baseline, runtime
from tests.test_agent_tools import CASE, row

pytestmark = pytest.mark.usefixtures("no_network")

BEFORE_PERIOD_END = "0000012345-23-000009"
AFTER_AS_OF = "0000012345-25-000099"


def with_filings(filings: list[Any]) -> Callable[..., dict[str, Any]]:
    inner = fake_baseline("insufficient_evidence", discrepancy())

    def fn(case: Case, client: object) -> dict[str, Any]:
        return {**inner(case, client), "filings": filings}

    return fn


def plan_input(tmp_path: Path, filings: list[Any]) -> dict[str, Any]:
    model = ScriptedChatModel(script=[])
    run_agent(CASE, runtime(tmp_path, model, with_filings(filings)))
    return dict(json.loads(str(model.seen[0][1].content)))


def test_the_prompt_states_the_search_schema_limits() -> None:
    schema = next(t for t in TOOL_SPECS if t["function"]["name"] == "search_filing_sections")["function"]["parameters"]
    terms = schema["properties"]["terms"]
    assert (terms["maxItems"], terms["items"]["maxLength"]) == (MAX_TERMS, MAX_TERM_CHARS)
    assert f"1 to {MAX_TERMS} terms, each at most {MAX_TERM_CHARS} characters" in PLAN_SYSTEM
    assert "Never guess" in PLAN_SYSTEM and "blocks_total" in PLAN_SYSTEM


def test_plan_context_lists_only_filings_between_period_end_and_as_of(tmp_path: Path) -> None:
    filings = [
        *GRAPH_FILINGS,
        row(BEFORE_PERIOD_END, "10-Q", "2023-11-01"),  # before the period end (2023-12-31)
        row(AFTER_AS_OF, "10-K/A", "2025-07-15"),  # after as_of (2025-06-30): never shown
    ]
    ctx = plan_input(tmp_path, filings)
    shown = [f["accession"] for f in ctx["visible_filings"]]
    expected = sorted(
        (f for f in GRAPH_FILINGS if CASE["period"]["end"] <= f["filed"] <= CASE["as_of"]),
        key=lambda f: (f["filed"], f["accession"]),
    )
    assert shown == [f["accession"] for f in expected] and shown
    assert BEFORE_PERIOD_END not in shown and AFTER_AS_OF not in shown
    assert ctx["visible_filings_truncated"] is False
    assert set(ctx["visible_filings"][0]) == {"accession", "form", "filed", "items", "primary_doc"}


def test_plan_context_caps_the_filing_list_and_says_so(tmp_path: Path) -> None:
    many = [row(f"0000012345-24-{i:06d}", "8-K", f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}") for i in range(50)]
    ctx = plan_input(tmp_path, many)
    assert len(ctx["visible_filings"]) == CONTEXT_FILINGS and ctx["visible_filings_truncated"] is True
    assert ctx["visible_filings"][0]["accession"] == "0000012345-24-000000"  # earliest first


def test_the_report_prompt_states_the_quote_rule() -> None:
    """SPEC-003 2.1: one verbatim quote per claim, copied from a cited passage, within the checked length."""
    assert (QUOTE_MIN_CHARS, QUOTE_MAX_CHARS) == (20, 300)
    assert "quote" in REPORT_SYSTEM and "verbatim" in REPORT_SYSTEM
    assert f"{QUOTE_MIN_CHARS} to {QUOTE_MAX_CHARS} characters" in REPORT_SYSTEM


def test_the_confirm_task_describes_both_confirmation_rules(tmp_path: Path) -> None:
    """SPEC-003 review fix: the model is told that a footing before/adjustment/after table row also counts."""
    task = str(plan_input(tmp_path, GRAPH_FILINGS)["task"])
    assert "the period end date and the correction" in task
    assert "previous value, the adjustment and the restated value in that order" in task
