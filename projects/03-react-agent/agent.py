"""The agent loop: reason -> act -> observe, with budgets, loop detection, and compaction."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from llm import LLM, ToolCall
from memory import Compactor, ShortTermMemory
from tools import ToolRegistry, to_json

SYSTEM_PROMPT = """\
You are a careful assistant working in a small file workspace.

How to work:
- For tasks with several steps, first write a plan with todo_write, then keep it up to date.
- Think briefly before each action, then call a tool. Use the calculator for any arithmetic.
- Base answers on what tools return. If a tool fails, read the error and change your approach.
- When the task is complete, reply with a short final answer and no tool calls.
"""


# #region budget
@dataclass
class Budget:
    max_steps: int = 12  # model calls per task
    max_seconds: float = 120.0  # wall-clock time per task
    max_tokens: int = 200_000  # total input + output tokens across all calls
# #endregion budget


# #region loop_detector
@dataclass
class LoopDetector:
    """Flags identical tool calls (same name + same arguments) repeated too often.

    The first time a call crosses ``warn_at`` we don't execute it; we return an error
    telling the model it is repeating itself. If it keeps going to ``stop_at``, we stop.
    """

    warn_at: int = 3
    stop_at: int = 5
    counts: Counter = field(default_factory=Counter)

    def check(self, call: ToolCall) -> str:
        key = (call.name, to_json(call.input))
        self.counts[key] += 1
        n = self.counts[key]
        if n >= self.stop_at:
            return "stop"
        if n >= self.warn_at:
            return "warn"
        return "ok"
# #endregion loop_detector


@dataclass
class AgentResult:
    status: str  # done | max_steps | timeout | token_budget | loop_detected | max_tokens | refusal
    answer: str
    steps: int
    tokens_used: int
    trace: list[str]
    memory: ShortTermMemory


@dataclass
class Agent:
    llm: LLM
    tools: ToolRegistry
    compactor: Compactor = field(default_factory=Compactor)
    budget: Budget = field(default_factory=Budget)
    system: str = SYSTEM_PROMPT
    clock: Callable[[], float] = time.monotonic
    on_event: Callable[[str], None] | None = None  # e.g. print, to watch the loop live

    # #region run
    def run(self, task: str) -> AgentResult:
        memory = ShortTermMemory(task)
        loops = LoopDetector()
        trace: list[str] = []
        tokens_used = 0
        started = self.clock()

        def log(line: str) -> None:
            trace.append(line)
            if self.on_event:
                self.on_event(line)

        def finish(status: str, answer: str, steps: int) -> AgentResult:
            log(f"[stop] {status}")
            return AgentResult(status, answer, steps, tokens_used, trace, memory)

        for step in range(1, self.budget.max_steps + 1):
            # Budgets are checked before each model call, so we never start work we can't afford.
            if self.clock() - started > self.budget.max_seconds:
                return finish("timeout", "Stopped: time budget exhausted.", step - 1)
            if tokens_used >= self.budget.max_tokens:
                return finish("token_budget", "Stopped: token budget exhausted.", step - 1)

            stage = self.compactor.maybe_compact(memory)
            if stage:
                log(f"[compact] {stage}; history is now ~{memory.token_estimate()} tokens")

            # Reason: the model sees the system prompt, tool definitions, and the history.
            response = self.llm.complete(self.system, memory.messages, self.tools.specs())
            tokens_used += response.input_tokens + response.output_tokens
            memory.add_assistant(response.content)
            if response.text:
                log(f"[thought] {response.text}")

            if response.stop_reason == "refusal":
                return finish("refusal", response.text or "The model declined this request.", step)
            if response.stop_reason == "max_tokens":
                # The turn was cut off; any tool_use in it may be incomplete, so don't run it.
                return finish("max_tokens", response.text or "Stopped: output token limit hit.", step)
            calls = response.tool_calls
            if not calls:  # end_turn (or another non-tool stop): this is the final answer
                return finish("done", response.text, step)

            # Act + observe: run every requested tool, return ALL results in ONE user message.
            results, stop_for_loop = [], False
            for call in calls:
                verdict = loops.check(call)
                if verdict == "ok":
                    content, is_error = self.tools.execute(call.name, call.input)
                else:
                    content, is_error = (
                        f"Loop detected: you already called {call.name} with these exact arguments "
                        "several times. Do not repeat it; try a different approach or finish.",
                        True,
                    )
                    stop_for_loop = stop_for_loop or verdict == "stop"
                log(f"[action] {call.name}({to_json(call.input)})")
                log(f"[observe]{' ERROR' if is_error else ''} {_preview(content)}")
                results.append(
                    {"type": "tool_result", "tool_use_id": call.id, "content": content, "is_error": is_error}
                )
            memory.add_tool_results(results)
            if stop_for_loop:
                return finish("loop_detected", "Stopped: the agent kept repeating the same call.", step)

        return finish("max_steps", "Stopped: step budget exhausted.", self.budget.max_steps)
    # #endregion run


def _preview(text: str, limit: int = 160) -> str:
    """Shorten long observations in the trace (the model still sees the full text)."""
    return text if len(text) <= limit else text[:limit] + f"... [{len(text) - limit} more chars]"
