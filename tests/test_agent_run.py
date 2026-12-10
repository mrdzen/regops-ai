"""SPEC-002 phase 4.1: the live chat-model factory, token and cost accounting, and the agent CLI. No network, no
model provider: the factory is only constructed, never called."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from src import chat_model
from src.agent import run as cli
from src.agent.budget import Limits, Prices
from src.agent.fake import ScriptedChatModel, tool_call
from src.agent.graph import run_agent
from tests.test_agent_graph import discrepancy, fake_baseline, report_call, runtime
from tests.test_agent_tools import CASE

pytestmark = pytest.mark.usefixtures("no_network")

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = (ROOT / "fixtures" / "raw" / "index.json").exists()


# --- chat model factory ---------------------------------------------------------------------------------------------


def test_factory_needs_a_key_and_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MODEL", "gpt-test")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY and LLM_MODEL"):
        chat_model.make_chat_model(1500)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", " ")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY and LLM_MODEL"):
        chat_model.make_chat_model(1500)


def test_factory_caps_output_and_does_not_store(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_MODEL", "gpt-test")
    m = chat_model.make_chat_model(1234)
    assert (m.model_name, m.max_tokens, m.store, m.max_retries) == ("gpt-test", 1234, False, 1)


def test_usage_comes_from_the_response_else_a_conservative_estimate() -> None:
    with_usage = AIMessage(content="x", usage_metadata={"input_tokens": 70, "output_tokens": 9, "total_tokens": 79})
    assert chat_model.usage_tokens(with_usage, est_input=500) == (70, 9)
    without = AIMessage(content="a" * 35)
    assert chat_model.usage_tokens(without, est_input=500) == (500, 10)


# --- cost accounting and the pre-call refusal with the fake model ---------------------------------------------------


def test_cost_is_charged_from_response_usage_in_decimal(tmp_path: Path) -> None:
    model = ScriptedChatModel(
        script=[tool_call("list_filings", {}, "l", tokens=(1000, 200)), AIMessage(content="stop"), report_call([])]
    )
    prices = Prices(Decimal("2.5"), Decimal("10"), True)
    rep = run_agent(
        CASE, runtime(tmp_path, model, fake_baseline("insufficient_evidence", discrepancy()), prices=prices)
    )
    # report_call carries (100, 20); the plain stop message has no usage, so it is estimated
    assert rep["agent"]["input_tokens"] >= 1100 and rep["agent"]["output_tokens"] >= 220
    expected = (rep["agent"]["input_tokens"] * Decimal("2.5") + rep["agent"]["output_tokens"] * 10) / Decimal(10**6)
    assert rep["agent"]["cost_usd"] == str(expected) and rep["agent"]["prices_known"] is True


def test_unknown_prices_use_the_ceiling_and_refuse_before_the_call(tmp_path: Path) -> None:
    model = ScriptedChatModel(script=[tool_call("list_filings", {}, "l")])
    rt = runtime(
        tmp_path,
        model,
        fake_baseline("insufficient_evidence", discrepancy()),
        prices=Prices(Decimal(5), Decimal(20), False),  # what Prices.from_env gives when prices are unset
        limits=Limits(max_cost_usd=Decimal("0.01")),  # the output cap alone costs 1500 * 20 / 1e6 = 0.03 at ceiling
    )
    rep = run_agent(CASE, rt)
    assert model.calls == 0 and rep["stop_reason"] == "budget_exhausted"
    assert rep["stop_detail"].startswith("max_cost_usd") and rep["agent"]["cost_usd"] == "0"
    assert rep["agent"]["prices_known"] is False and rep["status"] == "insufficient_evidence"


# --- CLI ------------------------------------------------------------------------------------------------------------


@pytest.fixture
def no_live_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*a: object, **k: object) -> None:
        raise AssertionError("a live model was constructed")

    monkeypatch.setattr(cli, "make_chat_model", refuse)


@pytest.mark.usefixtures("no_live_model")
def test_offline_mode_with_a_live_model_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--case", "P02", "--mode", "offline", "--model", "live"])
    assert "--mode offline never calls the model provider" in capsys.readouterr().err


@pytest.mark.usefixtures("no_live_model")
def test_a_live_batch_over_its_ceiling_is_refused_before_anything_runs(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--case", "P01", "--case", "P02", "--mode", "live", "--model", "live"])  # 2 x 0.20 > 0.20 default
    assert "worst case 0.40 USD exceeds --batch-usd 0.20" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["--case", "P01", "--case", "P02", "--mode", "live", "--model", "live", "--run-id", "x"])
    assert "--run-id needs exactly one case" in capsys.readouterr().err


@pytest.mark.skipif(not FIXTURES, reason="fixtures/raw/ not present (gitignored); offline CLI replay skipped")
def test_offline_fake_run_writes_a_labelled_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "agent"
    cli.main(
        [
            "--case",
            "P02",
            "--mode",
            "offline",
            "--model",
            "fake",
            "--out",
            str(out),
            "--results-dir",
            str(tmp_path / "results"),
            "--no-checkpoint",
        ]
    )
    rep = json.loads((out / "P02.offline.json").read_text())
    assert rep["versions"]["model_label"] == "fake" and rep["run_mode"] == "offline"
    assert rep["status"] == rep["baseline_status"]
    assert rep["agent"]["cost_usd"] == "0"  # a fake model is free, whatever LLM_PRICE_* says
    assert "P02 [offline/fake]" in capsys.readouterr().out
