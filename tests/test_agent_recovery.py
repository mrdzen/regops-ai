"""SPEC-002 phase 3: runs survive a crash through the PostgreSQL checkpointer (`run_id` is the thread id).

A resumed run must not repeat completed nodes (no second baseline, no repeated model call), must write one report,
and its numbers must still equal a fresh comparison: a lossy checkpoint round trip would change the delta.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, BaseMessage
from langgraph.checkpoint.postgres import PostgresSaver

from src.agent import graph
from src.agent.fake import ScriptedChatModel, tool_call
from src.agent.graph import run_agent
from tests.test_agent_graph import AMEND, CONFIRMING_DOC, discrepancy, fake_baseline, report_call, runtime
from tests.test_agent_tools import CASE, url

pytestmark = pytest.mark.usefixtures("no_network")

DOCS = {url(AMEND, "main.htm"): CONFIRMING_DOC}


class Crash(RuntimeError):
    """Stands in for a process dying in the middle of a node."""


def crash(messages: list[BaseMessage]) -> AIMessage:
    raise Crash("process died")


def fetch_first_hit(messages: list[BaseMessage]) -> AIMessage:
    """Plan step 2: register the block the search in step 1 found (read from the restored tool message)."""
    hit = json.loads(str(messages[-1].content))["data"]["hits"][0]
    return tool_call("get_evidence", {"blocks": [{"accession": AMEND, "block": hit["block"]}]}, "g")


def counting(fn: Callable[..., dict[str, Any]], calls: list[int]) -> Callable[..., dict[str, Any]]:
    def wrapped(*a: Any, **k: Any) -> dict[str, Any]:
        calls.append(1)
        return fn(*a, **k)

    return wrapped


def search() -> AIMessage:
    return tool_call("search_filing_sections", {"accession": AMEND, "terms": ["previously reported"]}, "s")


def rid() -> str:
    return f"T01-test-{uuid.uuid4().hex[:12]}"


def test_a_run_interrupted_after_act_resumes_without_repeating_completed_nodes(
    tmp_path: Path, pg_checkpointer: PostgresSaver
) -> None:
    run_id, baseline_calls = rid(), []
    bl = counting(fake_baseline("insufficient_evidence", discrepancy()), baseline_calls)

    first = ScriptedChatModel(script=[search(), crash])  # cycle 1 plans a search; cycle 2's model call dies
    rt1 = runtime(tmp_path, first, bl, DOCS)
    with pytest.raises(Crash):
        run_agent(CASE, rt1, run_id=run_id, checkpointer=pg_checkpointer)
    assert rt1.invocations == {}  # a crashed run leaves no entry behind
    assert first.calls == 2 and not (tmp_path / "agent" / "T01.offline.fake.json").exists()

    second = ScriptedChatModel(script=[fetch_first_hit, report_call([])])  # a new process: new model, new runtime
    rep = run_agent(CASE, runtime(tmp_path, second, bl, DOCS), run_id=run_id, checkpointer=pg_checkpointer)

    assert baseline_calls == [1]  # baseline ran once, before the crash
    assert second.calls == 2  # the failed plan call and the report call; cycle 1 was not repeated
    assert rep["agent"]["cycles"] == 2
    assert [t["tool"] for t in rep["agent"]["tool_log"]] == ["search_filing_sections", "get_evidence"]
    assert rep["run_id"] == run_id and rep["status"] == "confirmed_correction" and rep["resumed"] is True
    assert rep["comparison"]["delta"] == str(discrepancy().delta) == "-909332"
    stored = json.loads((tmp_path / "agent" / "T01.offline.fake.json").read_text())
    assert stored["run_id"] == run_id and stored["comparison"]["delta"] == "-909332"


def test_a_finished_run_id_returns_the_stored_report_without_model_calls(
    tmp_path: Path, pg_checkpointer: PostgresSaver
) -> None:
    run_id, baseline_calls = rid(), []
    bl = counting(fake_baseline("insufficient_evidence", discrepancy()), baseline_calls)
    done = run_agent(
        CASE,
        runtime(tmp_path, ScriptedChatModel(script=[search(), fetch_first_hit]), bl, DOCS),
        run_id=run_id,
        checkpointer=pg_checkpointer,
    )
    again_model = ScriptedChatModel(script=[crash])  # any model call would raise
    again = run_agent(CASE, runtime(tmp_path, again_model, bl, DOCS), run_id=run_id, checkpointer=pg_checkpointer)
    assert again == done and again_model.calls == 0 and baseline_calls == [1]

    # negative: a different run_id is a new run, not a replay of the stored one
    fresh_model = ScriptedChatModel(script=[])
    fresh = run_agent(CASE, runtime(tmp_path, fresh_model, bl, DOCS), run_id=rid(), checkpointer=pg_checkpointer)
    assert fresh_model.calls == 2 and baseline_calls == [1, 1]
    assert fresh["run_id"] != run_id and fresh["status"] == "insufficient_evidence"


def test_a_run_id_cannot_be_reused_for_another_case(tmp_path: Path, pg_checkpointer: PostgresSaver) -> None:
    run_id = rid()
    bl = fake_baseline("insufficient_evidence", discrepancy())
    run_agent(
        CASE, runtime(tmp_path, ScriptedChatModel(script=[]), bl, DOCS), run_id=run_id, checkpointer=pg_checkpointer
    )
    other = {**CASE, "case_id": "T02"}
    model = ScriptedChatModel(script=[])
    with pytest.raises(ValueError, match="belongs to another case"):
        run_agent(other, runtime(tmp_path, model, bl, DOCS), run_id=run_id, checkpointer=pg_checkpointer)
    with pytest.raises(ValueError, match="force_agent"):
        run_agent(
            CASE, runtime(tmp_path, model, bl, DOCS), run_id=run_id, force_agent=True, checkpointer=pg_checkpointer
        )
    assert model.calls == 0


# --- SPEC-003 2.2: checkpoints written before the quote check ---------------------------------------------------------


def unquoted_report(messages: list[BaseMessage]) -> AIMessage:
    """An agent-v2 style report: a cited claim with no `quote` field."""
    eid = json.loads(str(messages[-1].content))["EVIDENCE"][0]["evidence_id"]
    return report_call([{"statement": "Restated net loss.", "evidence_ids": [eid]}])


def test_an_unfinished_run_with_an_unquoted_stored_draft_resumes_as_cited_unverified(
    tmp_path: Path, pg_checkpointer: PostgresSaver, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = rid()
    bl = fake_baseline("insufficient_evidence", discrepancy())

    def dying_gate(*a: Any, **k: Any) -> Any:
        raise Crash("process died in final_gate")

    first = ScriptedChatModel(script=[search(), fetch_first_hit, unquoted_report])
    with monkeypatch.context() as m, pytest.raises(Crash):
        m.setattr(graph, "gate_claims", dying_gate)  # the draft is checkpointed, the gate never finishes
        run_agent(CASE, runtime(tmp_path, first, bl, DOCS), run_id=run_id, checkpointer=pg_checkpointer)

    second = ScriptedChatModel(script=[crash])  # the report is not asked for again
    rep = run_agent(CASE, runtime(tmp_path, second, bl, DOCS), run_id=run_id, checkpointer=pg_checkpointer)
    assert second.calls == 0
    assert rep["cause"]["label"] == "cited_unverified"
    assert [c["support"] for c in rep["cause"]["claims"]] == ["cited_unverified"]


def test_a_finished_spec_002_run_returns_its_stored_report_unchanged(
    tmp_path: Path, pg_checkpointer: PostgresSaver, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_id = rid()
    bl = fake_baseline("insufficient_evidence", discrepancy())
    with monkeypatch.context() as m:
        m.setattr(graph, "GRAPH_VERSION", "spec-002-v1")
        done = run_agent(
            CASE,
            runtime(tmp_path, ScriptedChatModel(script=[search(), fetch_first_hit, unquoted_report]), bl, DOCS),
            run_id=run_id,
            checkpointer=pg_checkpointer,
        )
    again = run_agent(
        CASE,
        runtime(tmp_path, ScriptedChatModel(script=[crash]), bl, DOCS),
        run_id=run_id,
        checkpointer=pg_checkpointer,
    )
    assert again == done and again["versions"]["graph"] == "spec-002-v1"
