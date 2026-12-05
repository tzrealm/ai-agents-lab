"""Tests for tools: calculator, file system, todo list, and the text-ReAct parser."""

import pytest

from react_text import parse_react
from tools import MemoryFS, TodoList, ToolError, build_tools, calculate


def test_calculator():
    assert calculate("2*420 + 3*135 + 45*4") == "1425"
    assert calculate("7/2") == "3.5"
    with pytest.raises(ToolError):
        calculate("__import__('os')")
    with pytest.raises(ToolError):
        calculate("1/0")


def test_registry_reports_bad_arguments_as_errors():
    registry = build_tools(MemoryFS(), TodoList())
    content, is_error = registry.execute("read_file", {"wrong": "x"})
    assert is_error and "bad arguments" in content
    assert {s["name"] for s in registry.specs()} == {"calculator", "list_files", "read_file", "write_file", "todo_write"}
    assert all(set(s) == {"name", "description", "input_schema"} for s in registry.specs())


def test_file_system_round_trip():
    fs = MemoryFS()
    fs.write_file("a.md", "hi")
    assert fs.read_file("a.md") == "hi"
    assert "a.md (2 chars)" in fs.list_files()


def test_todo_write_replaces_list_and_validates():
    todos = TodoList()
    out = todos.write([{"content": "plan", "status": "completed"}, {"content": "do", "status": "in_progress"}])
    assert "[x] plan" in out and "[~] do" in out
    assert not todos.all_done()
    todos.write([{"content": "plan", "status": "completed"}])
    assert todos.all_done()
    with pytest.raises(ToolError, match="at most one"):
        todos.write([{"content": "a", "status": "in_progress"}, {"content": "b", "status": "in_progress"}])
    with pytest.raises(ToolError, match="status"):
        todos.write([{"content": "a", "status": "done"}])
    assert todos.items == [{"content": "plan", "status": "completed"}]  # failed writes change nothing


def test_parse_react_text():
    step = parse_react('Thought: need math\nAction: calculator\nAction Input: {"expression": "1+1"}')
    assert (step.thought, step.action, step.action_input) == ("need math", "calculator", {"expression": "1+1"})
    assert parse_react("Thought: done\nFinal Answer: 2").final_answer == "2"
    assert parse_react("Thought: hmm\nAction: calculator\nAction Input: 1+1").error
    assert parse_react("I think the answer is 2").error
