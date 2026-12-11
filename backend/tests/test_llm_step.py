"""SPEC-002 phase 5: the E5 explanation step (`app/pipeline/llm.py`) on the LangChain chat-model interface, driven by a scripted
fake model. Prompt, schema, the single retry, the budget guard and the run record must behave as before."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, SystemMessage

from app.agent.fake import ScriptedChatModel, tool_call
from app.pipeline import llm
from app.pipeline.chat_model import CEILING_IN, CEILING_OUT, estimate_tokens
from app.pipeline.models import Evidence
from tests.test_agent_graph import discrepancy
from tests.test_agent_tools import CASE

pytestmark = pytest.mark.usefixtures("no_network")

EV = Evidence(
    evidence_id="ev-0000000001",
    accession="0000012345-25-000001",
    url="https://www.sec.gov/Archives/edgar/data/12345/000001234525000001/main.htm",
    filed="2025-02-01",
    section="10-K/A table block 2",
    locator="main.htm#block=2;char=10",
    text="Net income (loss) As previously reported (267,236) As restated (1,176,568)",
    sha256="0" * 64,
)
VALID = {
    "status": "confirmed_correction",
    "claims": [{"statement": "The 10-K/A restates net income.", "evidence_ids": ["ev-0000000001"]}],
    "missing_evidence": [],
    "limitations": [],
}
RUN_KEYS = {
    "ts",
    "run_mode",
    "case_id",
    "model",
    "prompt_version",
    "prompt_hash",
    "input_chars",
    "evidence_ids",
    "calls",
    "label",
    "prices_known",
    "error",
    "estimated_cost_usd",
    "input_tokens",
    "output_tokens",
    "latency_ms",
    "output",
}
CALL_KEYS = {
    "attempt",
    "response_model",
    "input_tokens",
    "output_tokens",
    "usage_reported",
    "latency_ms",
    "estimated_cost_usd",
    "status",
}


@pytest.fixture(autouse=True)
def prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PRICE_IN_PER_MTOK", "2")
    monkeypatch.setenv("LLM_PRICE_OUT_PER_MTOK", "8")


def reply(args: dict[str, Any], tokens: tuple[int, int] = (1000, 100)) -> Any:
    return tool_call("LLMReport", args, "r", tokens)


def explain(tmp_path: Path, *script: Any) -> tuple[Any, dict[str, Any], ScriptedChatModel, Path]:
    chat = ScriptedChatModel(script=list(script))
    runs = tmp_path / "llm_runs.jsonl"
    rep, meta = llm.OpenAILLM(chat=chat, runs=runs).explain(CASE, discrepancy(), [EV])
    return rep, meta, chat, runs


def test_valid_output_is_parsed_and_recorded(tmp_path: Path) -> None:
    rep, meta, chat, runs = explain(tmp_path, reply(VALID))
    assert rep is not None and rep.status == "confirmed_correction" and chat.calls == 1
    assert meta["error"] is None and meta["label"] == "live"
    assert meta["estimated_cost_usd"] == Decimal(1000 * 2 + 100 * 8) / Decimal(10**6)
    sys_msg, user_msg = chat.seen[0]
    assert isinstance(sys_msg, SystemMessage) and sys_msg.content == llm.SYSTEM
    assert user_msg.content == llm.build_input(CASE, discrepancy(), [EV])
    stored = json.loads(runs.read_text().splitlines()[-1])
    assert stored["estimated_cost_usd"] == "0.0028" and stored["output"]["status"] == "confirmed_correction"


def test_one_retry_after_a_schema_failure(tmp_path: Path) -> None:
    rep, meta, chat, _ = explain(tmp_path, reply({"status": "bogus"}), reply(VALID))
    assert rep is not None and chat.calls == 2 and meta["error"] is None
    # as before: an attempt that got a reply which failed the schema logs the reply and then the error
    assert [(c["attempt"], "error" in c) for c in meta["calls"]] == [(1, False), (1, True), (2, False)]


def test_a_second_failure_is_recorded_and_no_third_call_is_made(tmp_path: Path) -> None:
    rep, meta, chat, runs = explain(tmp_path, reply({"status": "bogus"}), reply({"claims": 3}), reply(VALID))
    assert rep is None and chat.calls == 2
    assert meta["error"] and json.loads(runs.read_text())["error"] == meta["error"]


def test_budget_guard_blocks_the_call(tmp_path: Path) -> None:
    runs = tmp_path / "llm_runs.jsonl"
    runs.write_text(json.dumps({"estimated_cost_usd": "2.999"}) + "\n")  # the spike budget is almost spent
    chat = ScriptedChatModel(script=[reply(VALID)])
    rep, meta = llm.OpenAILLM(chat=chat, runs=runs).explain(CASE, discrepancy(), [EV])
    assert rep is None and chat.calls == 0 and meta["calls"] == []
    assert meta["error"].startswith("budget guard")


def test_run_record_fields(tmp_path: Path) -> None:
    _, meta, _, runs = explain(tmp_path, reply(VALID))
    assert set(meta) == RUN_KEYS and set(meta["calls"][0]) == CALL_KEYS
    assert set(json.loads(runs.read_text())) == RUN_KEYS
    assert meta["prompt_version"] == llm.PROMPT_VERSION == "v1"


def test_the_live_factory_is_used_when_no_model_is_given(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    built: list[int] = []

    def factory(max_output_tokens: int) -> ScriptedChatModel:
        built.append(max_output_tokens)
        return ScriptedChatModel(script=[])

    monkeypatch.setattr(llm, "make_chat_model", factory)
    llm.OpenAILLM(runs=tmp_path / "r.jsonl")
    assert built == [llm.MAX_OUTPUT_TOKENS]


# --- token and cost accounting shared with the agent (`chat_model.Prices`, `usage_tokens`) ---------------------------


def test_a_reply_without_usage_is_charged_an_estimate_not_a_null_cost(tmp_path: Path) -> None:
    no_usage = tool_call("LLMReport", VALID, "r")
    no_usage = AIMessage(content="", tool_calls=no_usage.tool_calls)  # the provider returned no token usage
    rep, meta, _, runs = explain(tmp_path, no_usage)
    call = meta["calls"][0]
    assert rep is not None and call["usage_reported"] is False
    est_in = estimate_tokens(len(llm.SYSTEM) + len(llm.build_input(CASE, discrepancy(), [EV])))
    assert call["input_tokens"] == est_in and call["output_tokens"] > 0
    assert meta["estimated_cost_usd"] == (est_in * 2 + call["output_tokens"] * 8) / Decimal(10**6)
    assert llm.spent_so_far(runs) == meta["estimated_cost_usd"] > 0  # it counts against the spike budget


@pytest.mark.parametrize("unset", ["LLM_PRICE_IN_PER_MTOK", "LLM_PRICE_OUT_PER_MTOK"])
def test_unknown_or_partial_prices_cost_the_call_at_the_ceiling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unset: str
) -> None:
    monkeypatch.delenv(unset)
    _, meta, _, runs = explain(tmp_path, reply(VALID))
    assert meta["prices_known"] is False and meta["calls"][0]["usage_reported"] is True
    assert meta["estimated_cost_usd"] == (1000 * CEILING_IN + 100 * CEILING_OUT) / Decimal(10**6)
    assert llm.spent_so_far(runs) == meta["estimated_cost_usd"]


def test_known_prices_are_recorded_as_known(tmp_path: Path) -> None:
    _, meta, _, _ = explain(tmp_path, reply(VALID))
    assert meta["prices_known"] is True and meta["calls"][0]["usage_reported"] is True
