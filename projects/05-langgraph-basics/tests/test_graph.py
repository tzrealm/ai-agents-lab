"""Offline tests: a scripted chat model drives the graph; no API key, no network."""

import pytest
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from fake_model import ScriptedChatModel, calls_tools, says, tool_call
from fanout import build_map_reduce_graph, build_review_graph
from graph import build_agent
from main import WORKSPACE, scripted_model
from tools import build_tools, safe_eval


def run(graph, task="go", **config):
    return graph.invoke({"messages": [("user", task)]}, config or None)


def test_full_task_with_scripted_model():
    files = dict(WORKSPACE)
    model = scripted_model()
    result = run(build_agent(model, build_tools(files)))
    assert files["summary.txt"].startswith("Trip total: 855")
    assert result["steps"] == 4
    assert result["messages"][-1].content.startswith("The trip costs 855")
    # The model saw the tool results: the 2nd prompt ends with read_file's output
    assert "Flights: 420" in model.calls[1][-1].content


def test_tool_errors_become_tool_messages():
    model = ScriptedChatModel(replies=[
        calls_tools(tool_call("read_file", {"path": "missing.txt"}, "c1")),
        says("That file does not exist."),
    ])
    result = run(build_agent(model, build_tools({})))
    errors = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert errors and "No such file" in errors[0].content
    assert errors[0].status == "error"


def test_step_cap_stops_a_looping_model():
    looping = ScriptedChatModel(replies=[calls_tools(tool_call("calculator", {"expression": "1+1"}, "c"))])
    result = run(build_agent(looping, build_tools({}), max_steps=3))
    assert result["steps"] == 3
    assert "3-step limit" in result["messages"][-1].content


def test_step_cap_restarts_on_each_turn():
    model = ScriptedChatModel(replies=[
        says("one"),
        says("two"),
        calls_tools(tool_call("calculator", {"expression": "1+1"}, "c1")),
        says("three"),
    ])
    graph = build_agent(model, build_tools({}), max_steps=2, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "chat"}}
    results = [graph.invoke({"messages": [("user", "go")]}, config) for _ in range(3)]
    assert [r["messages"][-1].content for r in results] == ["one", "two", "three"]
    assert [r["steps"] for r in results] == [1, 1, 2]  # still counts within a turn


def test_give_up_answers_pending_tool_calls():
    model = ScriptedChatModel(replies=[
        calls_tools(tool_call("calculator", {"expression": "1+1"}, "c1"),
                    tool_call("write_file", {"path": "a.txt", "content": "hi"}, "c2")),
        says("Back on track."),
    ])
    files: dict[str, str] = {}
    graph = build_agent(model, build_tools(files), max_steps=1, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "chat"}}
    stopped = graph.invoke({"messages": [("user", "go")]}, config)
    skipped = [m for m in stopped["messages"] if isinstance(m, ToolMessage)]
    assert [m.tool_call_id for m in skipped] == ["c1", "c2"]
    assert all(m.content.startswith("Not run") for m in skipped)
    assert files == {}  # answered, but never executed
    assert "1-step limit" in stopped["messages"][-1].content

    resumed = graph.invoke({"messages": [("user", "try again")]}, config)
    assert resumed["messages"][-1].content == "Back on track."


def test_recursion_limit_is_a_backstop():
    looping = ScriptedChatModel(replies=[calls_tools(tool_call("calculator", {"expression": "1+1"}, "c"))])
    graph = build_agent(looping, build_tools({}), max_steps=1000)
    with pytest.raises(GraphRecursionError):
        graph.invoke({"messages": [("user", "go")]}, {"recursion_limit": 10})


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_interrupt_before_risky_tool(decision):
    files: dict[str, str] = {}
    model = ScriptedChatModel(replies=[
        calls_tools(tool_call("write_file", {"path": "a.txt", "content": "hi"}, "w1")),
        says("Done."),
    ])
    graph = build_agent(model, build_tools(files), require_approval=frozenset({"write_file"}),
                        checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": f"t-{decision}"}}

    paused = graph.invoke({"messages": [("user", "write a.txt")]}, config)
    assert paused["__interrupt__"][0].value["tool_calls"][0]["name"] == "write_file"
    assert graph.get_state(config).next == ("review",)
    assert files == {}  # nothing ran yet

    final = graph.invoke(Command(resume=decision), config)
    assert final["messages"][-1].content == "Done."
    if decision == "approve":
        assert files == {"a.txt": "hi"}
    else:
        assert files == {}
        assert any(getattr(m, "content", "") == "Denied by the user." for m in final["messages"])


def test_checkpointer_keeps_thread_history():
    model = ScriptedChatModel(replies=[says("first"), says("second")])
    graph = build_agent(model, build_tools({}), checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "chat"}}
    graph.invoke({"messages": [("user", "hi")]}, config)
    result = graph.invoke({"messages": [("user", "again")]}, config)
    assert [m.content for m in result["messages"]] == ["hi", "first", "again", "second"]


def test_static_fan_out_fan_in():
    out = build_review_graph().invoke({"text": "Maybe 3 apples.", "findings": []})
    assert len(out["findings"]) == 3
    assert "hedging: maybe" in out["report"]


def test_send_map_reduce():
    out = build_map_reduce_graph().invoke({"documents": ["a b", "c d e", ""], "counts": []})
    assert sorted(out["counts"]) == [(0, 2), (1, 3), (2, 0)]
    assert out["total"] == 5


def test_safe_eval_rejects_code():
    assert safe_eval("2 ** 3 - 1") == 7
    with pytest.raises(ValueError):
        safe_eval("__import__('os')")
