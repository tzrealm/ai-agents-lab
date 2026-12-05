"""Demo: run the tool-calling loop with the scripted fake LLM (default) or the Anthropic API.

    uv run python main.py                         # fake provider, no key needed
    uv run --extra anthropic python main.py --provider anthropic "What's 2**10 in km?"
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

from agent import AgentResult, run_agent
from llm import AnthropicLLM, LLMProvider, LLMResponse, ScriptedLLM, TextBlock, ToolUseBlock
from tools import DEFAULT_TOOLS, ToolRegistry

DEMO_PROMPT = (
    "What's the weather in Paris and Tokyo? Give Paris's temperature in Fahrenheit, "
    "and the average of the two Celsius temperatures."
)


def _tool_results(messages: list[dict[str, Any]]) -> dict[str, str]:
    """Collect every tool_result in the conversation, keyed by tool_use_id."""
    results: dict[str, str] = {}
    for message in messages:
        if message["role"] == "user" and isinstance(message["content"], list):
            for block in message["content"]:
                if block.get("type") == "tool_result":
                    results[block["tool_use_id"]] = block["content"]
    return results


# #region demo-script
def demo_script() -> list:
    """A scripted 4-turn conversation: parallel calls, an error and a retry, then an answer."""

    def final_answer(messages: list[dict[str, Any]]) -> LLMResponse:
        r = _tool_results(messages)
        text = (
            f"Weather: {r['call_paris']}; {r['call_tokyo']}.\n"
            f"Paris in Fahrenheit: {r['call_convert']}.\n"
            f"Average Celsius temperature: {r['call_avg_retry']} °C."
        )
        return LLMResponse([TextBlock(text)], stop_reason="end_turn")

    return [
        # Turn 1: two independent lookups requested in parallel.
        LLMResponse(
            [
                TextBlock("I'll look up both cities."),
                ToolUseBlock("call_paris", "get_weather", {"city": "Paris"}),
                ToolUseBlock("call_tokyo", "get_weather", {"city": "Tokyo"}),
            ],
            stop_reason="tool_use",
        ),
        # Turn 2: conversion plus a calculator call with unsupported syntax.
        LLMResponse(
            [
                ToolUseBlock("call_convert", "convert_units", {"value": 18.5, "from_unit": "c", "to_unit": "f"}),
                ToolUseBlock("call_avg", "calculator", {"expression": "avg(18.5, 24)"}),
            ],
            stop_reason="tool_use",
        ),
        # Turn 3: the model reads the error result and retries with plain arithmetic.
        LLMResponse(
            [ToolUseBlock("call_avg_retry", "calculator", {"expression": "(18.5 + 24) / 2"})],
            stop_reason="tool_use",
        ),
        # Turn 4: final answer built from the tool results.
        final_answer,
    ]


# #endregion demo-script


def print_trace(result: AgentResult) -> None:
    for call in result.tool_calls:
        flag = "ERROR" if call.result.is_error else "ok"
        print(f"  step {call.step} | {call.name}({json.dumps(call.input)}) -> [{flag}] {call.result.content}")
    print(f"\nstatus: {result.status} after {result.steps} model call(s)")
    print(f"answer:\n{result.final_text}")


def make_provider(name: str) -> LLMProvider:
    if name == "anthropic":
        return AnthropicLLM()
    return ScriptedLLM(demo_script())


def main(argv: list[str] | None = None) -> AgentResult:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--provider",
        choices=["fake", "anthropic"],
        default=os.environ.get("AGENT_PROVIDER", "fake"),
        help="LLM provider (default: fake, or $AGENT_PROVIDER)",
    )
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("prompt", nargs="?", default=DEMO_PROMPT)
    args = parser.parse_args(argv)

    if args.provider == "fake" and args.prompt != DEMO_PROMPT:
        parser.error("the fake provider only knows the built-in demo prompt; use --provider anthropic")

    print(f"provider: {args.provider}\nuser: {args.prompt}\n")
    result = run_agent(make_provider(args.provider), ToolRegistry(DEFAULT_TOOLS), args.prompt, max_steps=args.max_steps)
    print_trace(result)
    return result


if __name__ == "__main__":
    main()
