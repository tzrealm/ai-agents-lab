"""Append-only JSONL session log, and rebuilding conversation state from it.

The log is the source of truth. The in-memory ``messages`` list is a cache
that can always be reconstructed by replaying the log, which is what makes
resume, crash recovery, and offline replay for debugging possible.

Event types:
  session_start      {"task", "system"}
  user_message       {"text"}
  assistant_message  {"content": [blocks], "stop_reason"}
  tool_results       {"content": [tool_result blocks + optional text blocks]}
  compaction         {"summary", "keep_from"}  # replayed by compaction.apply_compaction
  interjection       {"text"}  # user text that arrived mid-task
  permission         {"tool", "subject", "allowed", "reason"}  # audit only
  run_end            {"status", "steps"}                       # audit only
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from compaction import apply_compaction

INTERRUPTED_RESULT = (
    "Interrupted: the session stopped before this tool call finished. "
    "Its effect is unknown; re-check the state before retrying."
)


# #region log
class SessionLog:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seq = len(read_events(self.path)) if self.path.exists() else 0

    def append(self, event_type: str, **data) -> dict:
        event = {"seq": self._seq, "ts": time.time(), "type": event_type, **data}
        # Open in append mode for every event: earlier lines are never rewritten.
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
            f.flush()
        self._seq += 1
        return event


def read_events(path: Path) -> list[dict]:
    events = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            break  # a torn final line from a crash: keep everything before it
    return events
# #endregion log


# #region rebuild
def rebuild_messages(events: list[dict]) -> list[dict]:
    """Replay the log into the message list the model should see next."""
    messages: list[dict] = []
    for event in events:
        kind = event["type"]
        if kind == "user_message":
            messages.append({"role": "user", "content": event["text"]})
        elif kind == "assistant_message":
            messages.append({"role": "assistant", "content": event["content"]})
        elif kind == "tool_results":
            messages.append({"role": "user", "content": event["content"]})
        elif kind == "interjection":
            messages = add_user_text(messages, event["text"])
        elif kind == "compaction":
            messages = apply_compaction(messages, event["summary"], event["keep_from"])
        # permission / run_end are audit records, not model input
    return repair_dangling_tool_uses(messages)


def repair_dangling_tool_uses(messages: list[dict]) -> list[dict]:
    """If the last assistant turn requested tools but no results were logged
    (crash, kill, cancel), add error results so the conversation is valid again.
    """
    if not messages or messages[-1]["role"] != "assistant":
        return messages
    content = messages[-1]["content"]
    pending = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
    if not pending:
        return messages
    results = [
        {"type": "tool_result", "tool_use_id": b["id"], "content": INTERRUPTED_RESULT, "is_error": True}
        for b in pending
    ]
    return messages + [{"role": "user", "content": results}]
# #endregion rebuild


def add_user_text(messages: list[dict], text: str) -> list[dict]:
    """Attach user text: to the pending user message if there is one, else as a new turn.

    Tool results must come first in a user message, so text is appended after them.
    """
    if messages and messages[-1]["role"] == "user":
        last = messages[-1]
        content = last["content"]
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else list(content)
        blocks.append({"type": "text", "text": text})
        return messages[:-1] + [{"role": "user", "content": blocks}]
    return messages + [{"role": "user", "content": text}]


def session_task(events: list[dict]) -> tuple[str, str]:
    """Return (task, system prompt) recorded at session start."""
    for event in events:
        if event["type"] == "session_start":
            return event["task"], event["system"]
    raise ValueError("Log has no session_start event")
