"""Short-term memory (the message history) and context compaction.

Compaction runs in two stages, cheapest first:

1. **Clear old tool results**: replace the content of all but the most recent tool
   results with a short placeholder. The tool calls themselves stay, so the model
   still knows what it did.
2. **Summarize**: if still over budget, fold everything except the most recent
   messages into one summary message (structured notes), keeping recent turns verbatim.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from llm import LLM, block_get, estimate_tokens

SUMMARY_HEADER = "[Context compacted] Earlier turns were replaced by this summary."
CLEARED_PLACEHOLDER = "[Old tool result cleared to save context. Re-run the tool if you need it.]"


@dataclass
class ShortTermMemory:
    """The conversation history for one task, plus notes that must survive compaction."""

    task: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    summary: str | None = None  # the latest compaction summary, if any
    compactions: int = 0

    def __post_init__(self) -> None:
        if not self.messages:
            self.messages.append({"role": "user", "content": self.task})

    def add_assistant(self, content: list[Any]) -> None:
        self.messages.append({"role": "assistant", "content": content})

    def add_tool_results(self, results: list[dict[str, Any]]) -> None:
        # All results for one assistant turn go back in ONE user message.
        self.messages.append({"role": "user", "content": results})

    def token_estimate(self) -> int:
        return estimate_tokens(self.messages)


# ---------------------------------------------------------------------------
# Summarizers
# ---------------------------------------------------------------------------


class Summarizer(Protocol):
    def summarize(self, messages: list[dict[str, Any]], previous: str | None) -> str: ...


def _blocks(message: dict[str, Any]) -> list[Any]:
    content = message["content"]
    return [{"type": "text", "text": content}] if isinstance(content, str) else list(content)


def _shorten(text: str, limit: int = 80) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


# #region deterministic_summarizer
class DeterministicSummarizer:
    """Builds structured notes from the history without calling a model.

    Useful in tests and as a fallback. It records what was tried, what came back,
    and which calls failed, which is most of what an agent needs to continue.
    """

    def summarize(self, messages: list[dict[str, Any]], previous: str | None) -> str:
        results: dict[str, tuple[str, bool]] = {}
        for message in messages:
            for block in _blocks(message):
                if block_get(block, "type") == "tool_result":
                    results[block_get(block, "tool_use_id")] = (
                        str(block_get(block, "content")),
                        bool(block_get(block, "is_error", False)),
                    )

        actions, errors, thoughts = [], [], []
        for message in messages:
            if message["role"] != "assistant":
                continue
            for block in _blocks(message):
                kind = block_get(block, "type")
                if kind == "text" and block_get(block, "text", "").strip():
                    thoughts.append(_shorten(block_get(block, "text")))
                elif kind == "tool_use":
                    args = json.dumps(block_get(block, "input"), sort_keys=True, ensure_ascii=False)
                    content, is_error = results.get(block_get(block, "id"), ("(no result)", False))
                    line = f"- {block_get(block, 'name')}({_shorten(args, 60)}) -> {_shorten(content)}"
                    (errors if is_error else actions).append(line)

        parts = []
        if previous:
            parts.append(previous)
        if actions:
            parts.append("Actions and results:\n" + "\n".join(actions))
        if errors:
            parts.append("Failed calls (do not repeat blindly):\n" + "\n".join(errors))
        if thoughts:
            parts.append(f"Last reasoning: {thoughts[-1]}")
        return "\n\n".join(parts) or "(nothing to summarize)"
# #endregion deterministic_summarizer


class LLMSummarizer:
    """Asks a model to write the summary. Use with a real provider."""

    PROMPT = (
        "Summarize the agent transcript below so the agent can continue the task with no other "
        "context. Keep: decisions made, facts learned (exact numbers, names, file paths), what "
        "failed and why, and what remains to do. Drop: raw tool output that is no longer needed. "
        "Prefer bullet points."
    )

    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    def summarize(self, messages: list[dict[str, Any]], previous: str | None) -> str:
        transcript = json.dumps(messages, default=str, ensure_ascii=False)
        if previous:
            transcript = f"Previous summary:\n{previous}\n\nNew transcript:\n{transcript}"
        response = self.llm.complete(
            system=self.PROMPT, messages=[{"role": "user", "content": transcript}], tools=[]
        )
        return response.text or (previous or "")


# ---------------------------------------------------------------------------
# Compactor
# ---------------------------------------------------------------------------


# #region compactor
@dataclass
class Compactor:
    threshold_tokens: int = 4000  # compact when the history estimate crosses this
    keep_recent_messages: int = 4  # always keep at least this many recent messages verbatim
    keep_recent_tool_results: int = 2  # stage 1 keeps this many newest tool results intact
    summarizer: Summarizer = field(default_factory=DeterministicSummarizer)
    notes: Callable[[], str] | None = None  # extra state to pin into the summary (e.g. todos)

    def maybe_compact(self, memory: ShortTermMemory) -> str | None:
        """Compact if over threshold. Returns which stage ran ("cleared"/"summarized") or None."""
        if memory.token_estimate() <= self.threshold_tokens:
            return None
        if self._clear_old_tool_results(memory) and memory.token_estimate() <= self.threshold_tokens:
            return "cleared"
        if self._summarize(memory):
            return "summarized"
        return "cleared"

    def _clear_old_tool_results(self, memory: ShortTermMemory) -> bool:
        result_blocks = [
            block
            for message in memory.messages
            if message["role"] == "user" and isinstance(message["content"], list)
            for block in message["content"]
            if block_get(block, "type") == "tool_result"
        ]
        old = result_blocks[: max(0, len(result_blocks) - self.keep_recent_tool_results)]
        changed = False
        for block in old:
            if block["content"] != CLEARED_PLACEHOLDER:
                block["content"] = CLEARED_PLACEHOLDER
                changed = True
        return changed

    def _summarize(self, memory: ShortTermMemory) -> bool:
        messages = memory.messages
        # Keep a verbatim tail that starts with an assistant message, so tool_use/tool_result
        # pairs are never split and roles still alternate after the summary (a user message).
        cut = max(1, len(messages) - self.keep_recent_messages)
        while cut < len(messages) and messages[cut]["role"] != "assistant":
            cut += 1
        if cut <= 1 or cut >= len(messages):
            return False  # nothing old enough to fold away

        folded = messages[1:cut]  # messages[0] is the task (or the previous summary)
        memory.summary = self.summarizer.summarize(folded, memory.summary)
        memory.messages = [{"role": "user", "content": self._summary_message(memory)}] + messages[cut:]
        memory.compactions += 1
        return True

    def _summary_message(self, memory: ShortTermMemory) -> str:
        parts = [SUMMARY_HEADER, f"Original task (verbatim):\n{memory.task}"]
        if self.notes:
            parts.append(f"Current notes:\n{self.notes()}")
        parts.append(f"Summary of earlier work:\n{memory.summary}")
        return "\n\n".join(parts)
# #endregion compactor
