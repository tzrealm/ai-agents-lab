"""Model providers behind one small interface.

Content blocks are plain dicts in Anthropic Messages format, so the same
message list can be logged as JSON, replayed, and sent to the real API:
  {"type": "text", "text": ...}
  {"type": "tool_use", "id": ..., "name": ..., "input": {...}}
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Protocol

DEFAULT_MODEL = "claude-opus-5-5"


@dataclass
class ModelTurn:
    content: list[dict]
    stop_reason: str  # "end_turn", "tool_use", "max_tokens", "refusal", ...


class LLM(Protocol):
    def complete(self, system: str, tools: list[dict], messages: list[dict]) -> ModelTurn: ...


class ScriptedLLM:
    """Deterministic fake: each step is a function of the conversation so far.

    A step returns a list of content blocks. If any block is a tool_use the
    stop reason is "tool_use", otherwise "end_turn".
    """

    def __init__(self, policy: Callable[[list[dict]], list[dict]]) -> None:
        self.policy = policy
        self.calls = 0

    def complete(self, system: str, tools: list[dict], messages: list[dict]) -> ModelTurn:
        self.calls += 1
        blocks = self.policy(messages)
        uses_tool = any(b["type"] == "tool_use" for b in blocks)
        return ModelTurn(content=blocks, stop_reason="tool_use" if uses_tool else "end_turn")


# #region anthropic
class AnthropicLLM:
    """Real provider using the Anthropic Python SDK (manual tool loop)."""

    def __init__(self, model: str | None = None, max_tokens: int = 16000) -> None:
        import anthropic  # imported lazily so tests never need it configured

        self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens

    def complete(self, system: str, tools: list[dict], messages: list[dict]) -> ModelTurn:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            tools=tools,
            messages=messages,
        )
        # Serialize SDK block objects to dicts so they can go into the JSONL log
        # and be sent back unchanged on the next request.
        blocks = [block.model_dump(exclude_none=True) for block in response.content]
        return ModelTurn(content=blocks, stop_reason=response.stop_reason or "end_turn")
# #endregion anthropic

