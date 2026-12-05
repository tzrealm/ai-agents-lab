"""LLM provider interface, a deterministic scripted fake, and an optional Anthropic provider.

The agent loop only talks to the `LLMProvider` protocol, so tests can swap in
`ScriptedLLM` (no network, no API key) and the demo can switch to `AnthropicLLM`.

Messages use the Anthropic Messages API shape throughout:
    {"role": "user" | "assistant", "content": str | list[block]}
where blocks are dicts such as {"type": "text", ...}, {"type": "tool_use", ...}
and {"type": "tool_result", ...}.
"""

from __future__ import annotations

import copy
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

DEFAULT_MODEL = "claude-opus-5-5"


# #region types
@dataclass(frozen=True)
class TextBlock:
    text: str
    type: str = "text"


@dataclass(frozen=True)
class ToolUseBlock:
    id: str
    name: str
    input: dict[str, Any]
    type: str = "tool_use"


Block = TextBlock | ToolUseBlock


@dataclass
class LLMResponse:
    """One model turn, normalized for the agent loop.

    `content` holds only the blocks the loop understands (text and tool_use).
    `raw_content` is what gets appended to the history as the assistant message;
    for a real provider it is the SDK's content list, passed back unchanged so
    blocks the loop ignores (for example thinking blocks) are preserved.
    """

    content: list[Block]
    stop_reason: str  # "end_turn" | "tool_use" | "max_tokens" | "refusal" | ...
    raw_content: Any = None

    def __post_init__(self) -> None:
        if self.raw_content is None:
            self.raw_content = [block_to_dict(b) for b in self.content]

    @property
    def text(self) -> str:
        return "".join(b.text for b in self.content if isinstance(b, TextBlock))

    @property
    def tool_uses(self) -> list[ToolUseBlock]:
        return [b for b in self.content if isinstance(b, ToolUseBlock)]


def block_to_dict(block: Block) -> dict[str, Any]:
    if isinstance(block, TextBlock):
        return {"type": "text", "text": block.text}
    return {"type": "tool_use", "id": block.id, "name": block.name, "input": block.input}


class LLMProvider(Protocol):
    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse: ...


# #endregion types


# #region fake
ScriptStep = LLMResponse | Callable[[list[dict[str, Any]]], LLMResponse]


@dataclass
class ScriptedLLM:
    """A deterministic fake LLM that replays a fixed script of turns.

    Each step is either a ready-made `LLMResponse` or a function that receives
    the conversation so far and returns one (useful for answers that depend on
    tool results). Every request is recorded in `calls` for assertions.
    """

    script: Sequence[ScriptStep]
    calls: list[dict[str, Any]] = field(default_factory=list)

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        # Deep-copy so later mutations of `messages` don't rewrite history here.
        snapshot = copy.deepcopy(messages)
        self.calls.append({"system": system, "messages": snapshot, "tools": tools})
        index = len(self.calls) - 1
        if index >= len(self.script):
            raise RuntimeError(f"ScriptedLLM ran out of script after {len(self.script)} turns")
        step = self.script[index]
        return step(snapshot) if callable(step) else step


# #endregion fake


# #region anthropic
class AnthropicLLM:
    """Real provider backed by the Anthropic Messages API.

    Requires the optional `anthropic` extra and credentials (for example
    `ANTHROPIC_API_KEY`). The model comes from `AGENT_MODEL`.
    """

    def __init__(self, model: str | None = None, max_tokens: int = 16000) -> None:
        import anthropic  # imported lazily so tests never need the SDK

        self.client = anthropic.Anthropic()
        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            tools=tools,
            messages=messages,
        )
        blocks: list[Block] = []
        for block in response.content:
            if block.type == "text":
                blocks.append(TextBlock(text=block.text))
            elif block.type == "tool_use":
                blocks.append(ToolUseBlock(id=block.id, name=block.name, input=dict(block.input)))
            # Other block types (e.g. thinking) are kept only in raw_content.
        return LLMResponse(
            content=blocks,
            stop_reason=response.stop_reason or "end_turn",
            raw_content=response.content,
        )


# #endregion anthropic
