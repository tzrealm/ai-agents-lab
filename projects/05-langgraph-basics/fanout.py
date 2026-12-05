"""Parallel fan-out / fan-in, two ways. No LLM needed, so it runs instantly.

1. Static fan-out: several edges leave one node; the targets run in the same
   superstep, and a reducer merges what they write.
2. Dynamic fan-out with Send: a conditional edge returns one Send per item,
   so the number of parallel branches is decided at run time (map-reduce).
"""

from __future__ import annotations

import operator
import re
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send


# #region static
class ReviewState(TypedDict):
    text: str
    findings: Annotated[list[str], operator.add]  # reducer: concatenate branch outputs
    report: str


def check_length(state: ReviewState) -> dict:
    n = len(state["text"].split())
    return {"findings": [f"length: {n} words" + (" (too long)" if n > 50 else "")]}


def check_numbers(state: ReviewState) -> dict:
    nums = re.findall(r"\d+(?:\.\d+)?", state["text"])
    return {"findings": [f"numbers: {len(nums)} found, verify each one"]}


def check_hedging(state: ReviewState) -> dict:
    hedges = [w for w in ("maybe", "probably", "might") if w in state["text"].lower()]
    return {"findings": [f"hedging: {', '.join(hedges) or 'none'}"]}


def join_findings(state: ReviewState) -> dict:
    return {"report": "\n".join(sorted(state["findings"]))}


def build_review_graph():
    builder = StateGraph(ReviewState)
    checks = {"length": check_length, "numbers": check_numbers, "hedging": check_hedging}
    for name, fn in checks.items():
        builder.add_node(name, fn)
        builder.add_edge(START, name)  # fan-out: all three start in the same superstep
    builder.add_node("join", join_findings)
    builder.add_edge(list(checks), "join")  # fan-in: join waits for all three
    builder.add_edge("join", END)
    return builder.compile()
# #endregion static


# #region send
class MapState(TypedDict):
    documents: list[str]
    counts: Annotated[list[tuple[int, int]], operator.add]
    total: int


class DocTask(TypedDict):
    index: int
    document: str


def fan_out(state: MapState) -> list[Send]:
    """One Send per document: each runs `count_words` with its own input."""
    return [Send("count_words", {"index": i, "document": d}) for i, d in enumerate(state["documents"])]


def count_words(task: DocTask) -> dict:
    return {"counts": [(task["index"], len(task["document"].split()))]}


def reduce_counts(state: MapState) -> dict:
    return {"total": sum(n for _, n in state["counts"])}


def build_map_reduce_graph():
    builder = StateGraph(MapState)
    builder.add_node("count_words", count_words)
    builder.add_node("reduce", reduce_counts)
    builder.add_conditional_edges(START, fan_out, ["count_words"])
    builder.add_edge("count_words", "reduce")
    builder.add_edge("reduce", END)
    return builder.compile()
# #endregion send
