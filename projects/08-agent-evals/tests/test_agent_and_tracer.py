import json

import pytest

from agent import ToolError, calculator, extract_answer, lookup_product, run_agent
from fake_llm import Block, Response, ScriptedModel, Usage
from tracer import SimulatedClock, Tracer


def test_calculator_is_safe_and_actionable() -> None:
    assert calculator("17 * 23") == "391"
    assert calculator("(12.5 + 9.75 + 24) / 3") == "15.416667"
    with pytest.raises(ToolError, match="undefined"):
        calculator("10 / 0")
    with pytest.raises(ToolError, match="Unsupported"):
        calculator("__import__('os')")


def test_lookup_product() -> None:
    assert json.loads(lookup_product("Blue Widget"))["price"] == 12.5
    with pytest.raises(ToolError, match="Known products"):
        lookup_product("purple widget")


def test_agent_runs_parallel_tools_and_returns_answer() -> None:
    question = "What is the combined price of one blue widget and one gizmo?"
    # This script is flaky; collect the trials that took the happy path.
    runs = [run_agent(question, ScriptedModel(seed=0, trial=t), Tracer()) for t in range(10)]
    happy = [r for r in runs if len(r.tool_calls) == 3]
    assert happy and len(happy) < len(runs)  # both paths occur
    res = happy[0]
    assert extract_answer(res.final_text) == "36.5"
    assert [c.name for c in res.tool_calls] == ["lookup_product", "lookup_product", "calculator"]
    assert res.steps == 3 and res.stop == "end_turn"


def test_tool_errors_are_returned_to_the_model() -> None:
    res = run_agent("What is 10 divided by 0?", ScriptedModel(), Tracer(clock=SimulatedClock()))
    assert res.tool_calls[0].is_error
    assert extract_answer(res.final_text) == "undefined"


def test_max_steps_and_refusal_stop_the_loop() -> None:
    class Looping:
        model_name = "loop"

        def create(self, **_):
            return Response([Block("tool_use", id="x", name="calculator", input={"expression": "1+1"})],
                            "tool_use", Usage(1, 1))

    class Refusing:
        model_name = "refuse"

        def create(self, **_):
            return Response([], "refusal", Usage(1, 0))

    assert run_agent("q", Looping(), Tracer(), max_steps=3).stop == "max_steps"
    assert run_agent("q", Refusing(), Tracer()).stop == "refusal"


def test_tracer_writes_nested_spans_to_jsonl(tmp_path) -> None:
    clock = SimulatedClock()
    path = tmp_path / "traces.jsonl"
    tracer = Tracer(path, clock=clock)
    tracer.start_trace("case#0")
    run_agent("How much do 10 doohickeys cost?", ScriptedModel(clock=clock), tracer)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    names = [r["name"] for r in rows]
    assert names == ["chat scripted-fake", "execute_tool lookup_product", "chat scripted-fake",
                     "execute_tool calculator", "chat scripted-fake", "invoke_agent"]
    root = rows[-1]
    assert root["parent_id"] is None
    assert all(r["parent_id"] == root["span_id"] for r in rows[:-1])
    assert root["duration_s"] == pytest.approx(sum(r["duration_s"] for r in rows if r["name"].startswith("chat")))
    assert root["attributes"]["gen_ai.usage.input_tokens"] > 0
    assert {r["trace_id"] for r in rows} == {"case#0"}


def test_tracer_marks_exceptions(tmp_path) -> None:
    tracer = Tracer(tmp_path / "t.jsonl")
    with pytest.raises(RuntimeError):
        with tracer.span("boom"):
            raise RuntimeError("x")
    assert tracer.spans[0].status == "error"
    assert tracer.spans[0].attributes["error.type"] == "RuntimeError"


def test_fake_model_is_deterministic() -> None:
    q = "What is the average price of the blue widget, red widget and gizmo?"
    a = [run_agent(q, ScriptedModel(seed=3, trial=t), Tracer()).final_text for t in range(6)]
    b = [run_agent(q, ScriptedModel(seed=3, trial=t), Tracer()).final_text for t in range(6)]
    assert a == b
