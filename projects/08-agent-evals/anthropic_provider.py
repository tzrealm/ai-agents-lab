"""Optional real providers backed by the Anthropic Python SDK.

Only used with `--provider anthropic` and ANTHROPIC_API_KEY set.
Install the extra first: `uv sync --extra anthropic`.
"""

from __future__ import annotations

import os
from typing import Any

DEFAULT_AGENT_MODEL = "claude-opus-5-5"
DEFAULT_JUDGE_MODEL = "claude-opus-5-5"


def _client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set; use the default fake provider instead.")
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover - depends on the optional extra
        raise RuntimeError("Install the optional extra: uv sync --extra anthropic") from exc
    return anthropic.Anthropic()


class AnthropicModel:
    """Model for the agent loop; returns the SDK response object unchanged."""

    def __init__(self, model: str | None = None):
        self.model_name = model or os.environ.get("AGENT_MODEL", DEFAULT_AGENT_MODEL)
        self.client = _client()

    def create(self, *, system: str, tools: list[dict], messages: list[dict]) -> Any:
        return self.client.messages.create(
            model=self.model_name,
            max_tokens=16000,
            system=system,
            tools=tools,
            messages=messages,
        )


class AnthropicJudge:
    """Judge model for the LLM-as-judge grader."""

    def __init__(self, model: str | None = None):
        self.model_name = model or os.environ.get("JUDGE_MODEL", DEFAULT_JUDGE_MODEL)
        self.client = _client()

    def complete(self, prompt: str) -> str:
        response = self.client.messages.create(
            model=self.model_name,
            max_tokens=16000,
            messages=[{"role": "user", "content": prompt}],
        )
        if response.stop_reason == "refusal":
            return ""  # parsed as an unparseable verdict, i.e. a failed grade
        return "".join(block.text for block in response.content if block.type == "text")
