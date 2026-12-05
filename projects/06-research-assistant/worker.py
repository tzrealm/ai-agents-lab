"""A research worker (subagent): a manual tool-calling loop with its own fresh context."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from llm import LLM, text_of
from prompts import WORKER_SYSTEM, worker_prompt
from search import SEARCH_TOOL, SearchIndex, run_search_tool


@dataclass(frozen=True)
class Subtask:
    id: str
    title: str
    objective: str
    query: str


@dataclass
class WorkerResult:
    subtask: Subtask
    notes: str
    sources: list[str] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)  # the worker's private transcript
    searches: int = 0
    stop: str = "end_turn"  # end_turn | max_tokens | refusal | max_turns | error
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.notes.strip())


# #region loop
def run_worker(
    llm: LLM,
    index: SearchIndex,
    subtask: Subtask,
    max_turns: int = 6,
    max_searches: int = 3,
) -> WorkerResult:
    """Run one subagent until it answers, refuses, or hits a budget."""
    # Context isolation: a brand-new message list that holds only this subtask.
    messages: list[dict] = [
        {
            "role": "user",
            "content": worker_prompt(
                subtask.id, subtask.title, subtask.objective, subtask.query, max_searches
            ),
        }
    ]
    result = WorkerResult(subtask=subtask, notes="", messages=messages)

    for _ in range(max_turns):
        response = llm.create(system=WORKER_SYSTEM, messages=messages, tools=[SEARCH_TOOL])
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "tool_use":
            # Execute every tool call, then send ALL results back in ONE user message.
            tool_results = [
                _execute_tool(block, index, result, max_searches)
                for block in response.content
                if block.type == "tool_use"
            ]
            messages.append({"role": "user", "content": tool_results})
            continue

        result.notes = text_of(response)
        result.stop = response.stop_reason
        if response.stop_reason == "refusal":
            result.error = "worker refused the subtask"
        elif response.stop_reason == "max_tokens":
            result.notes += "\n[notes truncated at max_tokens]"
        return result

    result.stop = "max_turns"
    result.error = f"no answer within {max_turns} turns"
    return result


def _execute_tool(block: Any, index: SearchIndex, result: WorkerResult, max_searches: int) -> dict:
    """Run one tool call and wrap the outcome as a tool_result block."""
    def tool_result(content: str, is_error: bool = False) -> dict:
        return {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error}

    if block.name != SEARCH_TOOL["name"]:
        return tool_result(f"Unknown tool: {block.name}", is_error=True)
    if result.searches >= max_searches:
        return tool_result("Search budget exhausted. Write your notes now.", is_error=True)
    try:
        text, doc_ids = run_search_tool(index, block.input)
    except (ValueError, TypeError) as exc:
        return tool_result(f"Invalid input: {exc}", is_error=True)
    result.searches += 1
    result.sources.extend(d for d in doc_ids if d not in result.sources)
    return tool_result(text)
# #endregion loop
