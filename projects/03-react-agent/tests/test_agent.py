"""Tests for the agent loop: termination, budgets, loop detection, error handling."""

from agent import Agent, Budget, LoopDetector
from llm import LLMResponse, RepeatLLM, ScriptedLLM, ToolCall, text_turn, tool_turn
from memory import Compactor
from tools import MemoryFS, TodoList, build_tools


def make_agent(llm, budget=None, clock=None, compactor=None):
    fs = MemoryFS({"a.txt": "alpha", "b.txt": "beta"})
    kwargs = {"llm": llm, "tools": build_tools(fs, TodoList()), "budget": budget or Budget()}
    if clock:
        kwargs["clock"] = clock
    kwargs["compactor"] = compactor or Compactor(threshold_tokens=10_000_000)
    return Agent(**kwargs), fs


def test_stops_on_final_answer():
    llm = ScriptedLLM([tool_turn("compute", ("calculator", {"expression": "6*7"})), text_turn("42")])
    agent, _ = make_agent(llm)
    result = agent.run("What is 6*7?")
    assert result.status == "done"
    assert result.answer == "42"
    assert result.steps == 2
    # The observation from the tool reached the model on the second call.
    last_user = llm.requests[1]["messages"][-1]
    assert last_user["content"][0]["content"] == "42"


def test_parallel_tool_results_go_back_in_one_user_message():
    llm = ScriptedLLM(
        [
            tool_turn("read both", ("read_file", {"path": "a.txt"}), ("read_file", {"path": "b.txt"})),
            text_turn("done"),
        ]
    )
    agent, _ = make_agent(llm)
    agent.run("read files")
    messages = llm.requests[1]["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    results = messages[-1]["content"]
    assert [r["type"] for r in results] == ["tool_result", "tool_result"]
    assert [r["content"] for r in results] == ["alpha", "beta"]
    tool_use_ids = [b["id"] for b in messages[1]["content"] if b["type"] == "tool_use"]
    assert [r["tool_use_id"] for r in results] == tool_use_ids


def test_tool_errors_are_fed_back_not_raised():
    llm = ScriptedLLM(
        [
            tool_turn("", ("read_file", {"path": "missing.txt"})),
            tool_turn("", ("no_such_tool", {})),
            tool_turn("", ("calculator", {"expression": "1/0"})),
            text_turn("gave up gracefully"),
        ]
    )
    agent, _ = make_agent(llm)
    result = agent.run("x")
    assert result.status == "done"
    errors = [m["content"][0] for m in llm.requests[3]["messages"] if m["role"] == "user" and isinstance(m["content"], list)]
    assert all(e["is_error"] for e in errors)
    assert "no such file" in errors[0]["content"]
    assert "Unknown tool" in errors[1]["content"]
    assert "division by zero" in errors[2]["content"]


def test_step_budget_stops_the_loop():
    llm = ScriptedLLM([tool_turn("", ("calculator", {"expression": f"{i}+1"})) for i in range(10)])
    agent, _ = make_agent(llm, budget=Budget(max_steps=3))
    result = agent.run("count forever")
    assert result.status == "max_steps"
    assert len(llm.requests) == 3


def test_time_budget_uses_injected_clock():
    ticks = iter([0, 1, 2, 50, 200])  # start, step1 check, step2 check, step3 check, ...
    llm = ScriptedLLM([tool_turn("", ("calculator", {"expression": f"{i}"})) for i in range(10)])
    agent, _ = make_agent(llm, budget=Budget(max_seconds=30), clock=lambda: next(ticks))
    result = agent.run("slow task")
    assert result.status == "timeout"
    assert len(llm.requests) == 2


def test_token_budget_stops_before_next_call():
    llm = RepeatLLM(tool_turn("", ("list_files", {})))  # each call reports 120 tokens
    agent, _ = make_agent(llm, budget=Budget(max_tokens=250))
    result = agent.run("x")
    assert result.status == "token_budget"
    assert llm.calls == 3  # 120, 240 (< 250), 360 -> stop
    assert result.tokens_used == 360


def test_loop_detection_warns_then_stops():
    llm = RepeatLLM(tool_turn("again", ("read_file", {"path": "a.txt"})))
    agent, _ = make_agent(llm)
    result = agent.run("x")
    assert result.status == "loop_detected"
    assert llm.calls == 5  # stop_at default
    # Calls 3 and 4 were not executed; the model got a warning instead.
    warnings = [line for line in result.trace if "Loop detected" in line]
    assert len(warnings) == 3


def test_loop_detector_ignores_different_arguments():
    detector = LoopDetector(warn_at=2, stop_at=3)
    assert detector.check(ToolCall("1", "read_file", {"path": "a"})) == "ok"
    assert detector.check(ToolCall("2", "read_file", {"path": "b"})) == "ok"
    assert detector.check(ToolCall("3", "read_file", {"path": "a"})) == "warn"
    assert detector.check(ToolCall("4", "read_file", {"path": "a"})) == "stop"


def test_max_tokens_and_refusal_stop_gracefully():
    cut_off = LLMResponse(
        content=[{"type": "text", "text": "partial"}, {"type": "tool_use", "id": "", "name": "write_file", "input": {}}],
        stop_reason="max_tokens",
    )
    agent, fs = make_agent(ScriptedLLM([cut_off]))
    result = agent.run("x")
    assert result.status == "max_tokens"
    assert "summary.txt" not in fs.files  # the truncated tool call was not executed

    refusal = LLMResponse(content=[], stop_reason="refusal")
    agent, _ = make_agent(ScriptedLLM([refusal]))
    result = agent.run("x")
    assert result.status == "refusal"
    assert result.answer


def test_demo_runs_end_to_end(capsys):
    import main

    assert main.main([]) == 0
    out = capsys.readouterr().out
    assert "Status: done" in out
    assert "Trip total: 1425 EUR" in out
    assert "[compact]" in out
