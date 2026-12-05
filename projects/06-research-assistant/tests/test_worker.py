from fake_llm import FakeResearchLLM, ScriptedLLM
from llm import LLMResponse, TextBlock, ToolUseBlock
from search import SearchIndex
from worker import Subtask, run_worker

INDEX = SearchIndex.from_dir()
SUBTASK = Subtask(id="s1", title="Costs", objective="Find the costs.", query="token cost")


def test_worker_searches_then_returns_cited_notes() -> None:
    llm = FakeResearchLLM()
    result = run_worker(llm, INDEX, SUBTASK)
    assert result.ok and result.stop == "end_turn"
    assert result.searches == 1
    assert "token-costs" in result.sources
    assert all(line.rstrip().endswith("]") for line in result.notes.splitlines())
    # user -> assistant(tool_use) -> user(tool_result) -> assistant(text)
    assert [m["role"] for m in result.messages] == ["user", "assistant", "user", "assistant"]


def test_all_tool_results_go_in_one_user_message() -> None:
    llm = ScriptedLLM([
        LLMResponse([
            ToolUseBlock("t1", "search_corpus", {"query": "evaluator"}),
            ToolUseBlock("t2", "search_corpus", {"query": "approval"}),
            ToolUseBlock("t3", "delete_files", {}),
        ], "tool_use"),
        LLMResponse([TextBlock("- done [evaluator-loops]")], "end_turn"),
    ])
    result = run_worker(llm, INDEX, SUBTASK)
    tool_msg = result.messages[2]
    assert tool_msg["role"] == "user"
    assert [b["tool_use_id"] for b in tool_msg["content"]] == ["t1", "t2", "t3"]
    assert [b["is_error"] for b in tool_msg["content"]] == [False, False, True]
    assert "Unknown tool" in tool_msg["content"][2]["content"]


def test_search_budget_is_enforced() -> None:
    calls = [ToolUseBlock(f"t{i}", "search_corpus", {"query": "agent"}) for i in range(3)]
    llm = ScriptedLLM([LLMResponse(calls, "tool_use"), LLMResponse([TextBlock("- ok [x]")], "end_turn")])
    result = run_worker(llm, INDEX, SUBTASK, max_searches=2)
    assert result.searches == 2
    assert result.messages[2]["content"][2]["is_error"] is True


def test_refusal_and_turn_cap() -> None:
    refused = run_worker(ScriptedLLM([LLMResponse([], "refusal")]), INDEX, SUBTASK)
    assert not refused.ok and refused.stop == "refusal"

    looping = ScriptedLLM([LLMResponse([ToolUseBlock(f"t{i}", "search_corpus", {"query": "agent"})], "tool_use") for i in range(2)])
    capped = run_worker(looping, INDEX, SUBTASK, max_turns=2, max_searches=5)
    assert capped.stop == "max_turns" and not capped.ok


def test_max_tokens_keeps_partial_notes() -> None:
    result = run_worker(ScriptedLLM([LLMResponse([TextBlock("- partial [token-costs]")], "max_tokens")]), INDEX, SUBTASK)
    assert result.ok and "truncated" in result.notes
