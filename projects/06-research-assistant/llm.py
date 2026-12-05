"""LLM providers: a small common interface plus an optional Anthropic provider.

Every provider exposes `create(system=..., messages=..., tools=...)` and returns an
object with `.content` (a list of blocks with a `.type`) and `.stop_reason`. That is
the shape of the Anthropic Messages API response, so the agent loops work unchanged
with the real SDK and with the deterministic fakes in `fake_llm.py`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol

DEFAULT_AGENT_MODEL = "claude-opus-5-5"
DEFAULT_WORKER_MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 16000


@dataclass
class TextBlock:
    text: str
    type: str = "text"


@dataclass
class ToolUseBlock:
    id: str
    name: str
    input: dict[str, Any]
    type: str = "tool_use"


@dataclass
class LLMResponse:
    content: list[Any]
    stop_reason: str


class LLM(Protocol):
    def create(
        self, *, system: str, messages: list[dict], tools: list[dict] | None = None
    ) -> Any: ...


class LLMError(RuntimeError):
    """Raised when the model refuses or returns something unusable."""


# #region anthropic
class AnthropicLLM:
    """Thin wrapper around `client.messages.create` (Anthropic Python SDK)."""

    def __init__(self, model: str, client: Any | None = None) -> None:
        if client is None:
            import anthropic  # imported lazily so tests never need the SDK

            client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
        self.model = model
        self.client = client

    def create(
        self, *, system: str, messages: list[dict], tools: list[dict] | None = None
    ) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        return self.client.messages.create(**kwargs)
# #endregion anthropic


def text_of(response: Any) -> str:
    """Join all text blocks of a response."""
    return "".join(block.text for block in response.content if block.type == "text")


def ask(llm: LLM, system: str, user: str) -> str:
    """One single-turn call without tools. Used by the planner, writer, and evaluator."""
    response = llm.create(system=system, messages=[{"role": "user", "content": user}])
    if response.stop_reason == "refusal":
        raise LLMError("The model refused this request.")
    text = text_of(response)
    if response.stop_reason == "max_tokens":
        text += "\n\n[warning: output truncated at max_tokens]"
    return text


def anthropic_providers() -> tuple[LLM, LLM]:
    """Lead and worker providers from env: AGENT_MODEL and WORKER_MODEL."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise LLMError("ANTHROPIC_API_KEY is not set; use the default fake provider instead.")
    lead = AnthropicLLM(os.environ.get("AGENT_MODEL", DEFAULT_AGENT_MODEL))
    worker = AnthropicLLM(os.environ.get("WORKER_MODEL", DEFAULT_WORKER_MODEL))
    return lead, worker
