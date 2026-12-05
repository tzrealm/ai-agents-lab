"""LLM providers: a deterministic scripted fake for tests, and an optional Anthropic client.

Messages use the Anthropic Messages API shape throughout:

    {"role": "user" | "assistant", "content": str | list[block]}

Blocks are plain dicts (``{"type": "text", ...}``, ``{"type": "tool_use", ...}``,
``{"type": "tool_result", ...}``) or, for real responses, the SDK's block objects.
``block_get`` reads a field from either form.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

DEFAULT_MODEL = "claude-opus-5-5"


def block_get(block: Any, key: str, default: Any = None) -> Any:
    """Read a field from a content block, whether it's a dict or an SDK object."""
    if isinstance(block, dict):
        return block.get(key, default)
    return getattr(block, key, default)


def estimate_tokens(obj: Any) -> int:
    """Rough token estimate: about 4 characters per token. Good enough for budgets."""
    text = obj if isinstance(obj, str) else json.dumps(obj, default=str, ensure_ascii=False)
    return max(1, len(text) // 4)


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


# #region response
@dataclass
class LLMResponse:
    """One model turn, normalized across providers."""

    content: list[Any]  # blocks to append verbatim as the assistant message
    stop_reason: str  # "end_turn" | "tool_use" | "max_tokens" | "refusal" | ...
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def text(self) -> str:
        return "\n".join(
            block_get(b, "text", "") for b in self.content if block_get(b, "type") == "text"
        ).strip()

    @property
    def tool_calls(self) -> list[ToolCall]:
        return [
            ToolCall(block_get(b, "id"), block_get(b, "name"), dict(block_get(b, "input") or {}))
            for b in self.content
            if block_get(b, "type") == "tool_use"
        ]
# #endregion response


class LLM(Protocol):
    def complete(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMResponse: ...


# ---------------------------------------------------------------------------
# Fake provider
# ---------------------------------------------------------------------------


def text_turn(text: str) -> LLMResponse:
    """A final answer: text only, stop_reason end_turn."""
    return LLMResponse(content=[{"type": "text", "text": text}], stop_reason="end_turn")


def tool_turn(thought: str, *calls: tuple[str, dict[str, Any]]) -> LLMResponse:
    """A ReAct step: a short thought followed by one or more tool calls."""
    content: list[Any] = []
    if thought:
        content.append({"type": "text", "text": thought})
    for name, tool_input in calls:
        content.append({"type": "tool_use", "id": "", "name": name, "input": tool_input})
    return LLMResponse(content=content, stop_reason="tool_use")


Step = LLMResponse | Callable[[str, list[dict[str, Any]]], LLMResponse]


@dataclass
class ScriptedLLM:
    """Deterministic fake LLM that replays a fixed script.

    Each script entry is an ``LLMResponse`` or a function ``(system, messages) -> LLMResponse``
    (useful when the reply should depend on what the agent sent). Every request is recorded
    in ``requests`` so tests can inspect exactly what the model saw.
    """

    script: list[Step]
    requests: list[dict[str, Any]] = field(default_factory=list)
    _next_id: int = 0

    def complete(self, system, messages, tools) -> LLMResponse:
        self.requests.append(
            {"system": system, "messages": json.loads(json.dumps(messages, default=str)), "tools": tools}
        )
        if len(self.requests) > len(self.script):
            raise RuntimeError("ScriptedLLM ran out of scripted turns")
        step = self.script[len(self.requests) - 1]
        response = step(system, messages) if callable(step) else step
        # Copy blocks and give tool_use blocks unique ids, like a real API would.
        content = []
        for block in response.content:
            block = dict(block)
            if block.get("type") == "tool_use":
                self._next_id += 1
                block["id"] = f"toolu_{self._next_id:03d}"
            content.append(block)
        return LLMResponse(
            content=content,
            stop_reason=response.stop_reason,
            input_tokens=estimate_tokens([system, messages, tools]),
            output_tokens=estimate_tokens(content),
        )


@dataclass
class RepeatLLM:
    """Fake LLM that returns the same response forever (for loop-detection demos)."""

    response: LLMResponse
    calls: int = 0

    def complete(self, system, messages, tools) -> LLMResponse:
        self.calls += 1
        content = [
            {**b, "id": f"toolu_r{self.calls:03d}"} if b.get("type") == "tool_use" else dict(b)
            for b in self.response.content
        ]
        return LLMResponse(content, self.response.stop_reason, 100, 20)


# ---------------------------------------------------------------------------
# Real provider (optional)
# ---------------------------------------------------------------------------


# #region anthropic
class AnthropicLLM:
    """Thin wrapper over the Anthropic Messages API. Only used when explicitly selected."""

    def __init__(self, model: str | None = None, max_tokens: int = 16000) -> None:
        import anthropic  # imported lazily so tests never need it configured

        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens

    def complete(self, system, messages, tools) -> LLMResponse:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            tools=tools,  # [{"name", "description", "input_schema"}, ...]
            messages=messages,
        )
        return LLMResponse(
            content=list(response.content),  # appended verbatim as the assistant turn
            stop_reason=response.stop_reason,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
# #endregion anthropic
