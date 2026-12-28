"""Demo: run the ReAct agent on a small budgeting task.

    uv run python main.py                       # scripted fake LLM (default, offline)
    uv run python main.py --provider anthropic  # real model; needs ANTHROPIC_API_KEY
    AGENT_PROVIDER=anthropic uv run python main.py

Optional env vars: AGENT_MODEL (default "claude-opus-5-5").

Example of output from Ollama qwen3.5:9b (the calc is not accurate, total cost should be 1425):
-----------------------------------------------------------------------------------------------------------------------
Task: Read the trip notes in the workspace, compute the total trip cost, and write a one-line summary to summary.txt.

[action] list_files({})
[observe] notes/flights.md (1005 chars)
notes/food.md (40 chars)
notes/hotel.md (998 chars)
[action] read_file({"path": "notes/flights.md"})
[observe] Round-trip flights: 2 people x 420 EUR each.
Seat map notes. Seat map notes. Seat map notes. Seat map notes. Seat map notes. Seat map notes. Seat map notes. Sea... [845 more chars]
[action] read_file({"path": "notes/food.md"})
[observe] Food budget: 45 EUR per day for 4 days.

[action] read_file({"path": "notes/hotel.md"})
[observe] Hotel: 3 nights at 135 EUR per night.
Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast ... [838 more chars]
[compact] cleared; history is now ~698 tokens
[action] calculator({"expression": "850 + 45 * 4 + 135 * 3"})
[observe] 1435
[action] write_file({"content": "Total trip cost: 1435 EUR (flights: 850, food: 180 for 4 days, hotel: 405 for 3 nights)", "path": "summary.txt"})
[observe] Wrote 87 chars to summary.txt
[compact] cleared; history is now ~767 tokens
[thought] I read all three trip note files:
- **Flights**: 850 EUR
- **Food**: 45 EUR/day × 4 days = 180 EUR  
- **Hotel**: 135 EUR/night × 3 nights = 405 EUR

Total trip cost: **1,435 EUR**

Written to summary.txt.
[stop] done

Status: done after 5 steps, ~2366 tokens
Compactions: 0
Answer: I read all three trip note files:
- **Flights**: 850 EUR
- **Food**: 45 EUR/day × 4 days = 180 EUR  
- **Hotel**: 135 EUR/night × 3 nights = 405 EUR

Total trip cost: **1,435 EUR**

Written to summary.txt.
summary.txt: Total trip cost: 1435 EUR (flights: 850, food: 180 for 4 days, hotel: 405 for 3 nights)

"""

from __future__ import annotations

import argparse
import os
import sys

from agent import Agent, Budget
from llm import AnthropicLLM, ScriptedLLM, text_turn, tool_turn
from memory import Compactor, DeterministicSummarizer, LLMSummarizer
from tools import MemoryFS, TodoList, build_tools

TASK = (
    "Read the trip notes in the workspace, compute the total trip cost, "
    "and write a one-line summary to summary.txt."
)


def demo_workspace() -> MemoryFS:
    return MemoryFS(
        {
            "notes/flights.md": "Round-trip flights: 2 people x 420 EUR each.\n" + "Seat map notes. " * 60,
            "notes/hotel.md": "Hotel: 3 nights at 135 EUR per night.\n" + "Breakfast menu. " * 60,
            "notes/food.md": "Food budget: 45 EUR per day for 4 days.\n",
        }
    )


def demo_plan(status: tuple[str, str, str, str]) -> tuple[str, dict]:
    steps = ["Find the notes", "Read every note", "Compute the total", "Write summary.txt"]
    return ("todo_write", {"todos": [{"content": c, "status": s} for c, s in zip(steps, status)]})


def scripted_demo() -> ScriptedLLM:
    """A scripted run that exercises planning, a tool error, a parallel call, and compaction."""
    return ScriptedLLM(
        [
            tool_turn("This has several steps, so I'll plan first.",
                      demo_plan(("in_progress", "pending", "pending", "pending"))),
            tool_turn("Let me see which notes exist.", ("list_files", {})),
            tool_turn("I'll read the flight note first.", ("read_file", {"path": "flights.md"})),
            tool_turn("The path needs the notes/ prefix. I'll read all three notes at once.",
                      ("read_file", {"path": "notes/flights.md"}),
                      ("read_file", {"path": "notes/hotel.md"}),
                      ("read_file", {"path": "notes/food.md"})),
            tool_turn("Notes read. Updating the plan before computing.",
                      demo_plan(("completed", "completed", "in_progress", "pending"))),
            tool_turn("Flights 2*420, hotel 3*135, food 45*4.", ("calculator", {"expression": "2*420 + 3*135 + 45*4"})),
            tool_turn("Total is 1425 EUR. Writing the summary.",
                      ("write_file", {"path": "summary.txt",
                                      "content": "Trip total: 1425 EUR (flights 840, hotel 405, food 180)."})),
            tool_turn("Marking everything done.", demo_plan(("completed",) * 4)),
            text_turn("The trip costs 1425 EUR in total (flights 840, hotel 405, food 180). "
                      "I wrote the summary to summary.txt."),
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", choices=["fake", "anthropic"], default=os.environ.get("AGENT_PROVIDER", "fake"))
    parser.add_argument("--compact-at", type=int, default=900, help="history token estimate that triggers compaction")
    args = parser.parse_args(argv)

    fs, todos = demo_workspace(), TodoList()
    if args.provider == "anthropic":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("Set ANTHROPIC_API_KEY to use --provider anthropic.", file=sys.stderr)
            return 1
        llm = AnthropicLLM()
        summarizer = LLMSummarizer(llm)
    else:
        llm = scripted_demo()
        summarizer = DeterministicSummarizer()

    agent = Agent(
        llm=llm,
        tools=build_tools(fs, todos),
        compactor=Compactor(threshold_tokens=args.compact_at, summarizer=summarizer, notes=todos.render),
        budget=Budget(max_steps=15),
        on_event=print,
    )
    print(f"Task: {TASK}\n")
    result = agent.run(TASK)
    print(f"\nStatus: {result.status} after {result.steps} steps, ~{result.tokens_used} tokens")
    print(f"Compactions: {result.memory.compactions}")
    print(f"Answer: {result.answer}")
    print(f"summary.txt: {fs.files.get('summary.txt', '(not written)')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
