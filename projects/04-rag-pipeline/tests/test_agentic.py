from agentic import RuleBasedLLM, run_agent
from llm import FakeResponse, ScriptedLLM, TextBlock, ToolUseBlock


def test_agent_searches_then_answers(corpus_retriever) -> None:
    llm = ScriptedLLM([
        FakeResponse([TextBlock("Let me look."), ToolUseBlock("t1", "search", {"query": "episodic memory"})], "tool_use"),
        FakeResponse([TextBlock("Episodic memory records past events [memory#1].")]),
    ])
    result = run_agent("What is episodic memory?", corpus_retriever, llm)
    assert result.stop_reason == "end_turn"
    assert result.searches == ["episodic memory"]
    assert "memory#1" in result.retrieved_ids
    # Second request carries: user question, assistant turn, one user turn of tool results.
    msgs = llm.requests[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    tool_result = msgs[2]["content"][0]
    assert tool_result["tool_use_id"] == "t1" and tool_result["is_error"] is False
    assert '<source id="memory#' in tool_result["content"]
    assert llm.requests[0]["tools"][0]["name"] == "search"


def test_parallel_tool_calls_share_one_user_message(corpus_retriever) -> None:
    llm = ScriptedLLM([
        FakeResponse([
            ToolUseBlock("t1", "search", {"query": "BM25"}),
            ToolUseBlock("t2", "search", {"query": "context window", "k": 2}),
        ], "tool_use"),
        FakeResponse([TextBlock("Done.")]),
    ])
    result = run_agent("Compare BM25 and context windows", corpus_retriever, llm)
    results = llm.requests[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert result.searches == ["BM25", "context window"]


def test_bad_tool_calls_become_errors_not_crashes(corpus_retriever) -> None:
    llm = ScriptedLLM([
        FakeResponse([
            ToolUseBlock("t1", "delete_everything", {}),
            ToolUseBlock("t2", "search", {"query": ""}),
            ToolUseBlock("t3", "search", {"query": "memory", "k": 99}),
        ], "tool_use"),
        FakeResponse([TextBlock("Sorry, I could not search.")]),
    ])
    result = run_agent("q", corpus_retriever, llm)
    results = llm.requests[1]["messages"][-1]["content"]
    assert [r["is_error"] for r in results] == [True, True, True]
    assert "unknown tool" in results[0]["content"]
    assert result.stop_reason == "end_turn" and result.searches == []


def test_agent_can_skip_retrieval(corpus_retriever) -> None:
    llm = ScriptedLLM([FakeResponse([TextBlock("Hi there!")])])
    result = run_agent("hello", corpus_retriever, llm)
    assert result.answer == "Hi there!" and result.searches == [] and result.steps == 1


def test_step_limit_and_special_stop_reasons(corpus_retriever) -> None:
    looping = ScriptedLLM([FakeResponse([ToolUseBlock(f"t{i}", "search", {"query": "loop"})], "tool_use") for i in range(3)])
    assert run_agent("q", corpus_retriever, looping, max_steps=3).stop_reason == "max_steps"

    truncated = ScriptedLLM([FakeResponse([TextBlock("Partial")], "max_tokens")])
    result = run_agent("q", corpus_retriever, truncated)
    assert result.stop_reason == "max_tokens" and result.answer.startswith("Partial")

    refused = ScriptedLLM([FakeResponse([], "refusal")])
    assert run_agent("q", corpus_retriever, refused).stop_reason == "refusal"


def test_rule_based_llm_end_to_end(corpus_retriever) -> None:
    result = run_agent("What is episodic memory?", corpus_retriever, RuleBasedLLM())
    assert result.steps == 2 and len(result.searches) == 1
    assert "[memory#" in result.answer
    assert run_agent("hello", corpus_retriever, RuleBasedLLM()).searches == []
