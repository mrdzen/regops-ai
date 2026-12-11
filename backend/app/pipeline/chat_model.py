"""The live chat model through LangChain (SPEC-002 phase 4) and its token accounting.

- `make_chat_model` builds a `ChatOpenAI` from `OPENAI_API_KEY` and `LLM_MODEL`; the output is capped per call, the
  provider is asked not to store the exchange, and a failed request is retried once.
- `usage_tokens` reads the provider's token usage from the response; when a response carries none it falls back to
  a conservative estimate, so a cost is never silently zero.
- `Prices` prices a call in `Decimal` from `LLM_PRICE_IN_PER_MTOK` / `LLM_PRICE_OUT_PER_MTOK`; unless both are set
  it uses the conservative ceiling and says the prices were not known. The E5 step (`llm.py`) and the agent
  (`app/agent/budget.py`) both count tokens and cost through this module.
- Budgets live with their callers; this module never decides whether to call.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from ..config import get_settings

CHARS_PER_TOKEN = 3.5
REQUEST_TIMEOUT_S = 60.0
CEILING_IN, CEILING_OUT = Decimal(5), Decimal(20)  # USD / 1M tokens, conservative when prices are unknown
MTOK = Decimal(1_000_000)


@dataclass(frozen=True)
class Prices:
    in_per_mtok: Decimal
    out_per_mtok: Decimal
    known: bool

    @classmethod
    def from_env(cls) -> Prices:
        s = get_settings()
        i, o = s.llm_price_in_per_mtok.strip(), s.llm_price_out_per_mtok.strip()
        if i and o:
            return cls(Decimal(i), Decimal(o), True)
        return cls(CEILING_IN, CEILING_OUT, False)

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (input_tokens * self.in_per_mtok + output_tokens * self.out_per_mtok) / MTOK


def estimate_tokens(chars: int) -> int:
    return math.ceil(chars / CHARS_PER_TOKEN)


def make_chat_model(max_output_tokens: int) -> ChatOpenAI:
    s = get_settings()
    model, key = s.llm_model.strip(), s.openai_api_key.strip()
    if not key or not model:
        raise RuntimeError("OPENAI_API_KEY and LLM_MODEL must be set for a live model run")
    return ChatOpenAI(
        model=model,
        api_key=SecretStr(key),  # passed explicitly: settings do not export `.env` into the process environment
        max_tokens=max_output_tokens,
        max_retries=1,
        timeout=REQUEST_TIMEOUT_S,
        store=False,
    )


def model_name(model: Any) -> str:
    """The provider's model name, or the class name of a model without one (a fake)."""
    return str(getattr(model, "model_name", None) or type(model).__name__)


def _tool_calls_chars(msg: BaseMessage) -> int:
    calls: Any = getattr(msg, "tool_calls", None) or []
    return len(json.dumps(calls, default=str)) if calls else 0


def usage_reported(msg: BaseMessage) -> bool:
    """True when the provider returned token usage for this response (otherwise `usage_tokens` estimates it)."""
    return bool(getattr(msg, "usage_metadata", None))


def usage_tokens(msg: BaseMessage, est_input: int) -> tuple[int, int]:
    """(input, output) tokens: the provider's usage, or `est_input` and an estimate of the reply when it has none."""
    u = getattr(msg, "usage_metadata", None)
    if u:
        return int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
    return est_input, estimate_tokens(len(str(msg.content)) + _tool_calls_chars(msg))
