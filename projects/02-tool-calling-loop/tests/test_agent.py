import time

from agent import execute_tool_calls, run_agent
from llm import LLMResponse, ScriptedLLM, TextBlock, ToolUseBlock
from main import DEMO_PROMPT, demo_script, main
from tools import DEFAULT_TOOLS, Tool, ToolRegistry


def registry() -> ToolRegistry:
    return ToolRegistry(DEFAULT_TOOLS)


def test_single_turn_without_tools_completes() -> None:
    llm = ScriptedLLM([LLMResponse([TextBlock("Hello!")], stop_reason="end_turn")])
    result = run_agent(llm, registry(), "hi")
    assert result.status == "completed"
    assert result.final_text == "Hello!"
    assert result.steps == 1
    assert len(llm.calls) == 1
    assert {t["name"] for t in llm.calls[0]["tools"]} == {"calculator", "get_weather", "convert_units"}


def test_parallel_tool_calls_return_all_results_in_one_user_message_in_order() -> None:
    llm = ScriptedLLM(
        [
            LLMResponse(
                [
                    ToolUseBlock("a", "get_weather", {"city": "Tokyo"}),
                    ToolUseBlock("b", "calculator", {"expression": "6 * 7"}),
                    ToolUseBlock("c", "get_weather", {"city": "Paris"}),
                ],
                stop_reason="tool_use",
            ),
            LLMResponse([TextBlock("done")], stop_reason="end_turn"),
        ]
    )
    result = run_agent(llm, registry(), "q")

    second_request = llm.calls[1]["messages"]
    # user, assistant(tool_use x3), user(tool_result x3)
    assert [m["role"] for m in second_request] == ["user", "assistant", "user"]
    results = second_request[2]["content"]
    assert [r["type"] for r in results] == ["tool_result"] * 3
    assert [r["tool_use_id"] for r in results] == ["a", "b", "c"]
    assert results[1]["content"] == "42"
    assert not any(r["is_error"] for r in results)
    assert result.status == "completed"


def test_assistant_turn_is_appended_unchanged() -> None:
    raw = [{"type": "thinking", "thinking": "", "signature": "sig"}, {"type": "text", "text": "ok"}]
    llm = ScriptedLLM([LLMResponse([TextBlock("ok")], stop_reason="end_turn", raw_content=raw)])
    result = run_agent(llm, registry(), "q")
    assert result.messages[-1] == {"role": "assistant", "content": raw}


def test_tool_error_is_sent_back_with_is_error_and_loop_continues() -> None:
    llm = ScriptedLLM(
        [
            LLMResponse([ToolUseBlock("x", "get_weather", {"city": "Atlantis"})], stop_reason="tool_use"),
            LLMResponse([ToolUseBlock("y", "get_weather", {"city": "Sydney"})], stop_reason="tool_use"),
            LLMResponse([TextBlock("Sydney is windy.")], stop_reason="end_turn"),
        ]
    )
    result = run_agent(llm, registry(), "q")
    error_result = llm.calls[1]["messages"][-1]["content"][0]
    assert error_result["tool_use_id"] == "x"
    assert error_result["is_error"] is True
    assert "Known cities" in error_result["content"]
    assert [c.result.is_error for c in result.tool_calls] == [True, False]
    assert result.status == "completed"


def test_unknown_tool_does_not_crash_the_loop() -> None:
    llm = ScriptedLLM(
        [
            LLMResponse([ToolUseBlock("z", "delete_database", {})], stop_reason="tool_use"),
            LLMResponse([TextBlock("I can't do that.")], stop_reason="end_turn"),
        ]
    )
    result = run_agent(llm, registry(), "q")
    assert result.tool_calls[0].result.is_error
    assert result.status == "completed"


def test_step_limit_stops_a_model_that_never_finishes() -> None:
    looping = LLMResponse([ToolUseBlock("loop", "calculator", {"expression": "1 + 1"})], stop_reason="tool_use")
    llm = ScriptedLLM([looping] * 10)
    result = run_agent(llm, registry(), "q", max_steps=3)
    assert result.status == "step_limit"
    assert result.steps == 3
    assert len(llm.calls) == 3


def test_max_tokens_and_refusal_are_reported_not_raised() -> None:
    cut = run_agent(ScriptedLLM([LLMResponse([TextBlock("partial")], stop_reason="max_tokens")]), registry(), "q")
    assert (cut.status, cut.final_text) == ("max_tokens", "partial")

    refused = run_agent(ScriptedLLM([LLMResponse([], stop_reason="refusal")]), registry(), "q")
    assert refused.status == "refusal"
    assert refused.final_text


def test_parallel_execution_preserves_order_even_when_calls_finish_out_of_order() -> None:
    def slow_echo(text: str, delay: float) -> str:
        time.sleep(delay)
        return text

    echo = Tool(
        name="echo",
        description="Echo text after a delay.",
        input_schema={"type": "object", "properties": {"text": {}, "delay": {}}, "required": ["text", "delay"]},
        func=slow_echo,
    )
    calls = [
        ToolUseBlock("1", "echo", {"text": "first", "delay": 0.05}),
        ToolUseBlock("2", "echo", {"text": "second", "delay": 0.0}),
    ]
    results = execute_tool_calls(ToolRegistry([echo]), calls, parallel=True)
    assert [r.content for r in results] == ["first", "second"]


def test_demo_script_runs_end_to_end() -> None:
    result = run_agent(ScriptedLLM(demo_script()), registry(), DEMO_PROMPT)
    assert result.status == "completed"
    assert result.steps == 4
    assert [c.result.is_error for c in result.tool_calls] == [False, False, False, True, False]
    assert "65.3 f" in result.final_text
    assert "21.25" in result.final_text


def test_main_defaults_to_fake_provider(capsys, monkeypatch) -> None:
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    result = main([])
    assert result.status == "completed"
    assert "provider: fake" in capsys.readouterr().out
