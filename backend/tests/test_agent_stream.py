"""SPEC-005 phase 5.1: `run_agent(on_step=...)` runs the same graph through LangGraph's stream and reports each
finished node with its checkpoint step; the report equals the one `invoke` gives."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agent.fake import ScriptedChatModel, stop_immediately, tool_call
from app.agent.graph import RunCancelled, Runtime, run_agent
from tests.test_agent_graph import AMEND, CASE, CONFIRMING_DOC, discrepancy, fake_baseline, runtime, unchanged
from tests.test_agent_tools import url

pytestmark = pytest.mark.usefixtures("no_network")


def flipping_runtime(tmp_path: Path) -> Runtime:
    model = ScriptedChatModel(
        script=[
            tool_call("search_filing_sections", {"accession": AMEND, "terms": ["previously reported"]}, "s"),
            lambda msgs: tool_call(
                "get_evidence",
                {
                    "blocks": [
                        {"accession": AMEND, "block": json.loads(str(msgs[-1].content))["data"]["hits"][0]["block"]}
                    ]
                },
                "g",
            ),
        ]
    )
    rt = runtime(
        tmp_path, model, fake_baseline("insufficient_evidence", discrepancy()), {url(AMEND, "main.htm"): CONFIRMING_DOC}
    )
    rt.clock = lambda: 1000.0  # a fixed clock, so duration_s is the same in both runs
    return rt


def _without_timing(rep: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in rep.items() if k != "duration_s"}


def test_streamed_run_gives_the_same_report_and_every_node_in_order(tmp_path: Path) -> None:
    plain = run_agent(CASE, flipping_runtime(tmp_path / "a"), run_id="r1", checkpointer=InMemorySaver())
    seen: list[tuple[int, str]] = []
    streamed = run_agent(
        CASE,
        flipping_runtime(tmp_path / "b"),
        run_id="r1",
        checkpointer=InMemorySaver(),
        on_step=lambda step, node, update: seen.append((step, node)) is None,
    )
    assert streamed["status"] == "confirmed_correction"
    assert json.dumps(_without_timing(streamed), default=str) == json.dumps(_without_timing(plain), default=str)
    nodes = [n for _, n in seen]
    assert nodes == [
        "baseline", "route", "plan", "act", "verify", "plan", "act", "verify", "report", "final_gate", "persist",
    ]  # fmt: skip
    steps = [s for s, _ in seen]
    assert steps == sorted(set(steps))  # unique and increasing: usable as event numbers


def test_the_update_carries_what_the_node_wrote(tmp_path: Path) -> None:
    updates: dict[str, dict[str, Any]] = {}

    def keep(step: int, node: str, update: dict[str, Any]) -> bool:
        updates[node] = update
        return True

    run_agent(CASE, flipping_runtime(tmp_path), run_id="r2", checkpointer=InMemorySaver(), on_step=keep)
    assert updates["route"]["routing"] == "adaptive_agent"
    assert updates["verify"]["status"] == "confirmed_correction"
    assert updates["persist"]["report"]["status"] == "confirmed_correction"


def test_returning_false_stops_between_nodes_and_keeps_the_checkpoints(tmp_path: Path) -> None:
    saver = InMemorySaver()
    seen: list[str] = []

    def stop_after_route(step: int, node: str, update: dict[str, Any]) -> bool:
        seen.append(node)
        return node != "route"

    rt = runtime(tmp_path, stop_immediately(), fake_baseline("insufficient_evidence", discrepancy()))
    with pytest.raises(RunCancelled):
        run_agent(CASE, rt, run_id="r3", checkpointer=saver, on_step=stop_after_route)
    assert seen == ["baseline", "route"]
    assert saver.get({"configurable": {"thread_id": "r3"}}) is not None


def test_the_deterministic_path_reports_its_four_nodes(tmp_path: Path) -> None:
    seen: list[str] = []
    rt = runtime(tmp_path, stop_immediately(), fake_baseline("no_correction_found", unchanged()))
    run_agent(CASE, rt, run_id="r4", checkpointer=InMemorySaver(), on_step=lambda s, n, u: seen.append(n) is None)
    assert seen == ["baseline", "route", "final_gate", "persist"]


def test_on_step_needs_a_checkpointer(tmp_path: Path) -> None:
    rt = runtime(tmp_path, stop_immediately(), fake_baseline("no_correction_found", unchanged()))
    with pytest.raises(ValueError, match="checkpointer"):
        run_agent(CASE, rt, on_step=lambda s, n, u: True)
