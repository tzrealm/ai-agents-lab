"""The harness: agent loop + permission gate + session log + compaction + budgets."""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from compaction import Summarizer, apply_compaction, choose_cut, estimate_size, simple_summarizer
from llm import LLM
from permissions import PermissionGate, PermissionRequest
from session import SessionLog, add_user_text, read_events, rebuild_messages, session_task
from tools import TOOL_SCHEMAS, execute_tool, permission_subject
from workspace import Workspace

SYSTEM_PROMPT = (
    "You are a careful coding agent working inside a sandboxed workspace. "
    "Use the tools to inspect files, make minimal edits, and run the tests. "
    "Never modify tests to make them pass. When the task is done, reply with a short summary."
)


@dataclass
class RunResult:
    status: str  # completed | max_steps | timeout | cancelled | max_tokens | refusal
    final_text: str
    steps: int
    messages: list[dict] = field(repr=False, default_factory=list)


class Agent:
    def __init__(
        self,
        llm: LLM,
        workspace: Workspace,
        gate: PermissionGate,
        log: SessionLog,
        system: str = SYSTEM_PROMPT,
        max_steps: int = 20,
        max_seconds: float = 300.0,
        max_context_chars: int = 40_000,
        keep_last: int = 6,
        summarizer: Summarizer = simple_summarizer,
        clock: Callable[[], float] = time.monotonic,
        on_event: Callable[[str], None] = lambda line: None,
    ) -> None:
        self.llm, self.workspace, self.gate, self.log = llm, workspace, gate, log
        self.system = system
        self.max_steps, self.max_seconds = max_steps, max_seconds
        self.max_context_chars, self.keep_last = max_context_chars, keep_last
        self.summarizer, self.clock, self.on_event = summarizer, clock, on_event
        self._inbox: queue.Queue[str] = queue.Queue()
        self._cancel = threading.Event()

    # ----- control surface (safe to call from another thread) ---------------

    def interject(self, text: str) -> None:
        """Queue a user message; it is delivered before the next model call."""
        self._inbox.put(text)

    def cancel(self) -> None:
        """Stop at the next safe point (before a model call or a tool call)."""
        self._cancel.set()

    # ----- entry points -----------------------------------------------------

    def start(self, task: str) -> RunResult:
        self.log.append("session_start", task=task, system=self.system)
        self.log.append("user_message", text=task)
        return self._loop([{"role": "user", "content": task}])

    # #region resume
    def resume(self, follow_up: str | None = None) -> RunResult:
        """Rebuild state from the log and keep going."""
        events = read_events(self.log.path)
        _, self.system = session_task(events)
        messages = rebuild_messages(events)
        last_logged = next(e for e in reversed(events) if e["type"] in
                           ("user_message", "assistant_message", "tool_results", "interjection", "compaction"))
        if last_logged["type"] == "assistant_message" and messages[-1]["role"] == "user":
            # rebuild_messages repaired a dangling tool_use; make the log agree.
            self.log.append("tool_results", content=messages[-1]["content"])
            self.on_event("resume: added error results for tool calls that never finished")
        if follow_up:
            self.interject(follow_up)
        self.on_event(f"resume: rebuilt {len(messages)} messages from {len(events)} events")
        return self._loop(messages)
    # #endregion resume

    # ----- the loop -----------------------------------------------------------

    # #region loop
    def _loop(self, messages: list[dict]) -> RunResult:
        steps, started = 0, self.clock()
        while True:
            if self._cancel.is_set():
                return self._finish("cancelled", messages, steps)
            if steps >= self.max_steps:
                return self._finish("max_steps", messages, steps)
            if self.clock() - started > self.max_seconds:
                return self._finish("timeout", messages, steps)

            messages = self._deliver_interjections(messages)
            messages = self._maybe_compact(messages)

            turn = self.llm.complete(self.system, TOOL_SCHEMAS, messages)
            steps += 1
            self.log.append("assistant_message", content=turn.content, stop_reason=turn.stop_reason)
            messages.append({"role": "assistant", "content": turn.content})
            for block in turn.content:
                if block["type"] == "text" and block["text"].strip():
                    self.on_event(f"model: {block['text']}")

            if turn.stop_reason in ("max_tokens", "refusal"):
                return self._finish(turn.stop_reason, messages, steps)
            tool_uses = [b for b in turn.content if b["type"] == "tool_use"]
            if not tool_uses:
                if not self._inbox.empty():
                    continue  # the user said something while the model was finishing
                return self._finish("completed", messages, steps)

            # ALL results for this turn go into ONE user message.
            results = [self._run_tool(block) for block in tool_uses]
            self.log.append("tool_results", content=results)
            messages.append({"role": "user", "content": results})
    # #endregion loop

    # #region run_tool
    def _run_tool(self, block: dict) -> dict:
        name, tool_input = block["name"], block["input"]
        if self._cancel.is_set():
            content, is_error = "Cancelled by the user before this tool ran.", True
        else:
            request = PermissionRequest(name, permission_subject(name, tool_input), tool_input)
            decision = self.gate.check(request)
            self.log.append("permission", tool=name, subject=request.subject,
                            allowed=decision.allowed, reason=decision.reason)
            if decision.allowed:
                content, is_error = execute_tool(self.workspace, name, tool_input)
            else:
                content, is_error = f"Permission denied ({decision.reason}).", True
        self.on_event(f"tool: {name}({permission_subject(name, tool_input)})"
                      f" -> {'error' if is_error else 'ok'}: {content.splitlines()[0] if content else ''}")
        return {"type": "tool_result", "tool_use_id": block["id"], "content": content, "is_error": is_error}
    # #endregion run_tool

    def _deliver_interjections(self, messages: list[dict]) -> list[dict]:
        while not self._inbox.empty():
            text = self._inbox.get_nowait()
            self.log.append("interjection", text=text)
            messages = add_user_text(messages, text)
            self.on_event(f"user (interjection): {text}")
        return messages

    def _maybe_compact(self, messages: list[dict]) -> list[dict]:
        if estimate_size(messages) <= self.max_context_chars:
            return messages
        cut = choose_cut(messages, self.keep_last)
        if cut is None:
            return messages
        summary = self.summarizer(messages[1:cut])
        self.log.append("compaction", summary=summary, keep_from=cut)
        compacted = apply_compaction(messages, summary, cut)
        self.on_event(f"compaction: {len(messages)} -> {len(compacted)} messages")
        return compacted

    def _finish(self, status: str, messages: list[dict], steps: int) -> RunResult:
        final_text = ""
        if messages and messages[-1]["role"] == "assistant":
            final_text = "\n".join(b["text"] for b in messages[-1]["content"] if b["type"] == "text")
        self.log.append("run_end", status=status, steps=steps)
        self.on_event(f"run_end: {status} after {steps} model calls")
        return RunResult(status, final_text, steps, messages)

