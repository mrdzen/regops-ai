"""The live chat model through LangChain (SPEC-002 phase 4) and its token accounting.

- `make_chat_model` builds a `ChatOpenAI` from `OPENAI_API_KEY` and `LLM_MODEL`; the output is capped per call, the
  provider is asked not to store the exchange, and a failed request is retried once.
- `usage_tokens` reads the provider's token usage from the response; when a response carries none it falls back to
  a conservative estimate, so a cost is never silently zero.
- Budgets and prices live with their callers (`src/agent/budget.py`); this module never decides whether to call.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI

CHARS_PER_TOKEN = 3.5
REQUEST_TIMEOUT_S = 60.0


def estimate_tokens(chars: int) -> int:
    return math.ceil(chars / CHARS_PER_TOKEN)


def make_chat_model(max_output_tokens: int) -> ChatOpenAI:
    model = os.getenv("LLM_MODEL", "").strip()
    if not os.getenv("OPENAI_API_KEY", "").strip() or not model:
        raise RuntimeError("OPENAI_API_KEY and LLM_MODEL must be set for a live model run")
    return ChatOpenAI(
        model=model,
        max_tokens=max_output_tokens,
        max_retries=1,
        timeout=REQUEST_TIMEOUT_S,
        store=False,
    )


def _tool_calls_chars(msg: BaseMessage) -> int:
    calls: Any = getattr(msg, "tool_calls", None) or []
    return len(json.dumps(calls, default=str)) if calls else 0


def usage_tokens(msg: BaseMessage, est_input: int) -> tuple[int, int]:
    """(input, output) tokens: the provider's usage, or `est_input` and an estimate of the reply when it has none."""
    u = getattr(msg, "usage_metadata", None)
    if u:
        return int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0))
    return est_input, estimate_tokens(len(str(msg.content)) + _tool_calls_chars(msg))
