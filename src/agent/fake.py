"""Scripted chat models for tests and `--model fake` runs: no network, no cost. Labelled as fakes in every report."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedChatModel(GenericFakeChatModel):
    """Returns the next scripted reply on each call. A reply is an `AIMessage` or a callable that builds one from the
    messages it receives (to react to tool results). When the script runs out it stops: a plain reply, no tool
    calls. `calls` counts invocations."""

    # AIMessage or Callable[[list[BaseMessage]], AIMessage]; typed Any so pydantic does not coerce callables
    script: list[Any] = []
    calls: int = 0
    seen: list[list[BaseMessage]] = []
    messages: Any = iter(())  # unused; GenericFakeChatModel requires the field

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> ScriptedChatModel:
        return self

    def _generate(
        self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kw: Any
    ) -> ChatResult:
        self.calls += 1
        self.seen.append(list(messages))
        step = self.script.pop(0) if self.script else AIMessage(content="done")
        msg: AIMessage = step(messages) if callable(step) else step
        return ChatResult(generations=[ChatGeneration(message=msg)])


def stop_immediately() -> ScriptedChatModel:
    """The 'no agent effort' model: plans no tool call and submits no report."""
    return ScriptedChatModel(script=[])


def tool_call(name: str, args: dict[str, Any], call_id: str, tokens: tuple[int, int] = (100, 20)) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
        usage_metadata={"input_tokens": tokens[0], "output_tokens": tokens[1], "total_tokens": sum(tokens)},
    )
