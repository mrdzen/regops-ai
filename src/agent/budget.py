"""Run budgets for one agent investigation (SPEC-002; PRODUCT §4 defaults, all configurable).

Every model call and every tool call is checked against the limits BEFORE it is made. A model call is charged its
worst case (estimated input plus the output cap) for the check, then its actual usage after the call. Prices come
from `LLM_PRICE_IN_PER_MTOK` / `LLM_PRICE_OUT_PER_MTOK`; when they are unset the conservative ceiling of `src/llm.py`
is used for checks and costs, and the report says the prices were not known. Money is `Decimal`.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from decimal import Decimal
from typing import TypedDict

from ..llm import CEILING_IN, CEILING_OUT

MTOK = Decimal(1_000_000)


@dataclass(frozen=True)
class Limits:
    max_cycles: int = 6
    max_tool_calls: int = 20
    max_tokens: int = 60_000
    max_seconds: float = 120.0
    max_cost_usd: Decimal = Decimal("0.20")
    max_output_tokens: int = 1_500  # per model call


@dataclass(frozen=True)
class Prices:
    in_per_mtok: Decimal
    out_per_mtok: Decimal
    known: bool

    @classmethod
    def from_env(cls) -> Prices:
        i, o = os.getenv("LLM_PRICE_IN_PER_MTOK", "").strip(), os.getenv("LLM_PRICE_OUT_PER_MTOK", "").strip()
        if i and o:
            return cls(Decimal(i), Decimal(o), True)
        return cls(CEILING_IN, CEILING_OUT, False)

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (input_tokens * self.in_per_mtok + output_tokens * self.out_per_mtok) / MTOK


class Counters(TypedDict):
    cycles: int
    tool_calls: int
    sec_requests: int
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    started_at: float


def new_counters(started_at: float) -> Counters:
    return {
        "cycles": 0,
        "tool_calls": 0,
        "sec_requests": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": Decimal(0),
        "started_at": started_at,
    }


def estimate_tokens(chars: int) -> int:
    return math.ceil(chars / 3.5)


def time_left(c: Counters, limits: Limits, now: float) -> str | None:
    if now - c["started_at"] >= limits.max_seconds:
        return f"max_seconds {limits.max_seconds:g}"
    return None


def check_model_call(c: Counters, limits: Limits, prices: Prices, est_input_tokens: int, now: float) -> str | None:
    """None if a model call with this input fits every limit, else the name of the limit it would break."""
    if t := time_left(c, limits, now):
        return t
    worst_tokens = est_input_tokens + limits.max_output_tokens
    if c["input_tokens"] + c["output_tokens"] + worst_tokens > limits.max_tokens:
        return f"max_tokens {limits.max_tokens}"
    if c["cost_usd"] + prices.cost(est_input_tokens, limits.max_output_tokens) > limits.max_cost_usd:
        return f"max_cost_usd {limits.max_cost_usd}"
    return None


def check_tool_call(c: Counters, limits: Limits, now: float) -> str | None:
    if t := time_left(c, limits, now):
        return t
    if c["tool_calls"] >= limits.max_tool_calls:
        return f"max_tool_calls {limits.max_tool_calls}"
    return None


def charge_model_call(c: Counters, prices: Prices, input_tokens: int, output_tokens: int) -> None:
    c["input_tokens"] += input_tokens
    c["output_tokens"] += output_tokens
    c["cost_usd"] += prices.cost(input_tokens, output_tokens)
