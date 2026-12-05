"""Demo: the ReAct agent as a LangGraph graph, plus a fan-out/fan-in example.

    uv run python main.py                       # scripted fake model (default, offline)
    uv sync --extra anthropic                   # once, to install langchain-anthropic
    uv run python main.py --provider anthropic  # real model; needs ANTHROPIC_API_KEY

Optional env vars: AGENT_MODEL (default "claude-opus-5-5").
"""

from __future__ import annotations

import argparse
import os
import sys

from langgraph.checkpoint.memory import InMemorySaver

from fake_model import ScriptedChatModel, calls_tools, says, tool_call
from fanout import build_map_reduce_graph, build_review_graph
from graph import build_agent
from tools import build_tools

TASK = (
    "Read trip.txt, compute the total trip cost with the calculator, "
    "and write a one-line summary to summary.txt."
)
WORKSPACE = {"trip.txt": "Flights: 420\nHotel: 3 nights at 95 per night\nFood: 150\n"}


def scripted_model() -> ScriptedChatModel:
    """What a good model might do on TASK, replayed deterministically."""
    return ScriptedChatModel(replies=[
        calls_tools(tool_call("read_file", {"path": "trip.txt"}, "c1"), text="First, read the notes."),
        calls_tools(tool_call("calculator", {"expression": "420 + 3 * 95 + 150"}, "c2")),
        calls_tools(tool_call("write_file", {"path": "summary.txt",
                                             "content": "Trip total: 855 (flights 420, hotel 285, food 150)."}, "c3")),
        says("The trip costs 855 in total; the summary is in summary.txt."),
    ])


def real_model():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY to use --provider anthropic.")
    try:
        from langchain_anthropic import ChatAnthropic
    except ImportError:
        sys.exit("Run `uv sync --extra anthropic` first.")
    return ChatAnthropic(model=os.environ.get("AGENT_MODEL", "claude-opus-5-5"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["fake", "anthropic"],
                        default=os.environ.get("AGENT_PROVIDER", "fake"))
    args = parser.parse_args()

    files = dict(WORKSPACE)
    model = real_model() if args.provider == "anthropic" else scripted_model()
    graph = build_agent(model, build_tools(files), max_steps=8, checkpointer=InMemorySaver())

    print("== Agent graph ==")
    print(graph.get_graph().draw_mermaid())

    config = {"configurable": {"thread_id": "demo"}, "recursion_limit": 50}
    for update in graph.stream({"messages": [("user", TASK)]}, config, stream_mode="updates"):
        for node, delta in update.items():
            for msg in (delta or {}).get("messages", []):
                calls = getattr(msg, "tool_calls", None)
                detail = ", ".join(f"{c['name']}({c['args']})" for c in calls) if calls else msg.content
                print(f"[{node}] {str(detail).strip().replace(chr(10), ' | ')}")

    state = graph.get_state(config)  # the checkpointer kept the whole thread
    print(f"\nSteps: {state.values['steps']}, messages: {len(state.values['messages'])}")
    print("summary.txt:", files.get("summary.txt"))

    print("\n== Fan-out / fan-in ==")
    review = build_review_graph().invoke({"text": "We might need 3 more days, maybe 4.", "findings": []})
    print(review["report"])
    totals = build_map_reduce_graph().invoke({"documents": ["a b c", "d e", "f"], "counts": []})
    print("word counts:", sorted(totals["counts"]), "total:", totals["total"])


if __name__ == "__main__":
    main()
