"""SPEC-005 phase 2: one `Settings` class replaces the scattered `os.getenv` / `load_dotenv` reads, with the same
behaviour: environment first, then `.env`, empty values unset, values read at call time."""

from decimal import Decimal
from pathlib import Path

import pytest

from app import config
from app.config import get_settings
from app.pipeline.chat_model import CEILING_IN, CEILING_OUT, Prices, make_chat_model
from app.pipeline.sec_client import DEFAULT_TOTAL_BUDGET, SecClient


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", path)
    return path


def _client(tmp_path: Path) -> SecClient:
    return SecClient(offline=True, raw_dir=tmp_path / "raw", results_dir=tmp_path / "results")


def test_env_file_is_read_and_the_environment_wins(env_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file.write_text("LLM_MODEL=from-file\nREDIS_KEY_PREFIX=from-file\n", encoding="utf-8")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("REDIS_KEY_PREFIX", "from-env")
    s = get_settings()
    assert s.llm_model == "from-file"
    assert s.redis_key_prefix == "from-env"


def test_settings_follow_the_environment_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "first")
    assert get_settings().llm_model == "first"
    monkeypatch.setenv("LLM_MODEL", "second")
    assert get_settings().llm_model == "second"


def test_empty_prices_are_unknown_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PRICE_IN_PER_MTOK", "")
    monkeypatch.setenv("LLM_PRICE_OUT_PER_MTOK", "")
    assert Prices.from_env() == Prices(CEILING_IN, CEILING_OUT, False)


def test_set_prices_are_decimal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PRICE_IN_PER_MTOK", "0.40")
    monkeypatch.setenv("LLM_PRICE_OUT_PER_MTOK", "1.60")
    assert Prices.from_env() == Prices(Decimal("0.40"), Decimal("1.60"), True)


def test_a_rate_above_two_is_clamped_not_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_REQUESTS_PER_SECOND", "5")
    assert _client(tmp_path).rps == 2.0
    monkeypatch.setenv("SEC_REQUESTS_PER_SECOND", "1")
    assert _client(tmp_path).rps == 1.0


def test_sec_budget_defaults_when_unset_or_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_TOTAL_BUDGET", "")
    assert _client(tmp_path).total_budget == DEFAULT_TOTAL_BUDGET
    monkeypatch.setenv("SEC_TOTAL_BUDGET", "7")
    assert _client(tmp_path).total_budget == 7


def test_chat_model_gets_the_key_from_env_file(env_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings do not export `.env` into the process environment, so the key is handed to the client explicitly."""
    env_file.write_text("OPENAI_API_KEY=sk-from-file\nLLM_MODEL=gpt-test\n", encoding="utf-8")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    chat = make_chat_model(100)
    assert chat.openai_api_key is not None
    assert chat.openai_api_key.get_secret_value() == "sk-from-file"


def test_empty_value_means_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_KEY_PREFIX", "")
    assert get_settings().redis_key_prefix == "regops"
