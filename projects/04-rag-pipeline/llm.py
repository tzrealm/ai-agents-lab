"""LLM providers with an Anthropic-Messages-shaped interface.

Every provider exposes `create(system, messages, tools) -> response`, where the
response has `.content` (a list of blocks with `.type` == "text" or "tool_use")
and `.stop_reason`. The fake providers return the small dataclasses below; the
real one returns the Anthropic SDK's objects, which have the same attributes.
"""

import os
from dataclasses import dataclass, field
from typing import Any, Protocol

DEFAULT_MODEL = "claude-opus-5-5"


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
class FakeResponse:
    content: list[Any]
    stop_reason: str = "end_turn"


class LLM(Protocol):
    def create(self, system: str, messages: list[dict], tools: list[dict] | None = None) -> Any: ...


@dataclass
class ScriptedLLM:
    """Replays a fixed list of responses and records every request (for tests)."""

    responses: list[FakeResponse]
    requests: list[dict] = field(default_factory=list)

    def create(self, system: str, messages: list[dict], tools: list[dict] | None = None) -> FakeResponse:
        # Snapshot the messages: the caller keeps appending to the same list.
        self.requests.append({"system": system, "messages": list(messages), "tools": tools})
        if not self.responses:
            raise RuntimeError("ScriptedLLM ran out of responses")
        return self.responses.pop(0)


class AnthropicLLM:
    """Real provider. Requires `ANTHROPIC_API_KEY`; model from `AGENT_MODEL`."""

    def __init__(self, model: str | None = None) -> None:
        import anthropic  # imported lazily so offline runs never need it

        self.client = anthropic.Anthropic()
        self.model = model or os.environ.get("AGENT_MODEL", DEFAULT_MODEL)

    def create(self, system: str, messages: list[dict], tools: list[dict] | None = None) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 16000,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        return self.client.messages.create(**kwargs)


def use_real_provider(provider: str) -> bool:
    """provider is "offline", "anthropic", or "auto" (real only if a key is set)."""
    if provider == "anthropic":
        return True
    if provider == "auto":
        return bool(os.environ.get("ANTHROPIC_API_KEY"))
    return False
