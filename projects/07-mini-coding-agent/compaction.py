"""Simple context compaction.

When the conversation gets too large, keep the original task, replace the
middle with a summary, and keep the most recent turns verbatim. The cut is
placed at an assistant message so every tool_use keeps its tool_result.

Compaction is recorded in the session log as ``{"summary", "keep_from"}``
and replayed with the same function, so a resumed session sees exactly the
context the original one saw.
"""

from __future__ import annotations

import json
from typing import Callable

Summarizer = Callable[[list[dict]], str]


def estimate_size(messages: list[dict]) -> int:
    """Crude size proxy: characters of the JSON encoding (not real tokens)."""
    return len(json.dumps(messages, ensure_ascii=False))


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if block.get("type") == "text":
            parts.append(block["text"])
        elif block.get("type") == "tool_use":
            parts.append(f"called {block['name']}({json.dumps(block['input'])[:80]})")
        elif block.get("type") == "tool_result":
            first_line = str(block.get("content", "")).splitlines()[:1]
            flag = " [error]" if block.get("is_error") else ""
            parts.append(f"result{flag}: {' '.join(first_line)[:120]}")
    return "; ".join(parts)


def simple_summarizer(messages: list[dict]) -> str:
    """Deterministic summary: one line per message. Swap in an LLM call for real use."""
    lines = [f"- {m['role']}: {_text_of(m['content'])}" for m in messages]
    return "Summary of earlier work (older turns were compacted):\n" + "\n".join(lines)


def choose_cut(messages: list[dict], keep_last: int) -> int | None:
    """Index of the first message to keep verbatim, or None if nothing to compact.

    The kept tail must start with an assistant message so that (a) roles still
    alternate after the merged first user message and (b) no tool_result is
    separated from its tool_use.
    """
    start = max(1, len(messages) - keep_last)
    for i in range(start, len(messages)):
        if messages[i]["role"] == "assistant":
            return i if i > 1 else None
    return None


# #region apply
def apply_compaction(messages: list[dict], summary: str, keep_from: int) -> list[dict]:
    """First user message + summary, followed by messages[keep_from:]."""
    task = messages[0]["content"]
    task_text = task if isinstance(task, str) else _text_of(task)
    head = {"role": "user", "content": f"{task_text}\n\n{summary}"}
    return [head] + messages[keep_from:]
# #endregion apply
