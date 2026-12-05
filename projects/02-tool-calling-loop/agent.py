"""The tool-calling loop: ask the model, run the tools it requests, send results back, repeat."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from llm import LLMProvider, ToolUseBlock
from tools import ToolRegistry, ToolResult

DEFAULT_SYSTEM = (
    "You are a helpful assistant with access to tools. Use the calculator for arithmetic "
    "and call independent tools in parallel when you can. Answer concisely."
)


@dataclass
class ToolCallRecord:
    step: int
    id: str
    name: str
    input: dict[str, Any]
    result: ToolResult


@dataclass
class AgentResult:
    status: str  # "completed" | "step_limit" | "max_tokens" | "refusal" | "<other stop_reason>"
    final_text: str
    steps: int
    messages: list[dict[str, Any]]
    tool_calls: list[ToolCallRecord] = field(default_factory=list)


# #region execute
def execute_tool_calls(
    registry: ToolRegistry,
    tool_uses: list[ToolUseBlock],
    parallel: bool = True,
) -> list[ToolResult]:
    """Run every requested tool; results come back in the same order as `tool_uses`."""
    if parallel and len(tool_uses) > 1:
        with ThreadPoolExecutor(max_workers=len(tool_uses)) as pool:
            # pool.map preserves input order even if calls finish out of order.
            return list(pool.map(lambda tu: registry.execute(tu.name, tu.input), tool_uses))
    return [registry.execute(tu.name, tu.input) for tu in tool_uses]


def build_tool_result_message(tool_uses: list[ToolUseBlock], results: list[ToolResult]) -> dict[str, Any]:
    """ONE user message holding one tool_result per tool_use, matched by id."""
    return {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": tu.id,
                "content": result.content,
                "is_error": result.is_error,
            }
            for tu, result in zip(tool_uses, results, strict=True)
        ],
    }


# #endregion execute


# #region loop
def run_agent(
    llm: LLMProvider,
    registry: ToolRegistry,
    user_prompt: str,
    *,
    system: str = DEFAULT_SYSTEM,
    max_steps: int = 8,
    parallel: bool = True,
) -> AgentResult:
    messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
    records: list[ToolCallRecord] = []
    tools = registry.definitions()

    for step in range(1, max_steps + 1):
        response = llm.complete(system=system, messages=messages, tools=tools)
        # Append the assistant turn unchanged (including blocks we don't parse).
        messages.append({"role": "assistant", "content": response.raw_content})

        if response.stop_reason == "tool_use" and response.tool_uses:
            tool_uses = response.tool_uses
            results = execute_tool_calls(registry, tool_uses, parallel=parallel)
            records += [
                ToolCallRecord(step, tu.id, tu.name, tu.input, r) for tu, r in zip(tool_uses, results, strict=True)
            ]
            messages.append(build_tool_result_message(tool_uses, results))
            continue

        if response.stop_reason == "end_turn":
            return AgentResult("completed", response.text, step, messages, records)
        if response.stop_reason == "max_tokens":
            # Output was cut off mid-turn; surface what we have instead of crashing.
            return AgentResult("max_tokens", response.text, step, messages, records)
        if response.stop_reason == "refusal":
            text = response.text or "The model declined to answer this request."
            return AgentResult("refusal", text, step, messages, records)
        # stop_sequence, pause_turn, or anything new: stop and report it.
        return AgentResult(response.stop_reason, response.text, step, messages, records)

    return AgentResult(
        "step_limit",
        f"Stopped after {max_steps} steps without a final answer.",
        max_steps,
        messages,
        records,
    )


# #endregion loop
