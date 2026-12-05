"""Tests for short-term memory and two-stage context compaction."""

from llm import ScriptedLLM, text_turn
from memory import (
    CLEARED_PLACEHOLDER,
    SUMMARY_HEADER,
    Compactor,
    DeterministicSummarizer,
    LLMSummarizer,
    ShortTermMemory,
)


def add_step(memory, i, result="x" * 400, is_error=False):
    memory.add_assistant(
        [{"type": "text", "text": f"thinking {i}"}, {"type": "tool_use", "id": f"t{i}", "name": "read_file", "input": {"path": f"f{i}"}}]
    )
    memory.add_tool_results([{"type": "tool_result", "tool_use_id": f"t{i}", "content": result, "is_error": is_error}])


def roles(memory):
    return [m["role"] for m in memory.messages]


def test_no_compaction_under_threshold():
    memory = ShortTermMemory("task")
    add_step(memory, 1)
    before = [dict(m) for m in memory.messages]
    assert Compactor(threshold_tokens=10_000).maybe_compact(memory) is None
    assert memory.messages == before


def test_stage_one_clears_old_tool_results_only():
    memory = ShortTermMemory("task")
    for i in range(4):
        add_step(memory, i)
    compactor = Compactor(threshold_tokens=memory.token_estimate() - 1, keep_recent_tool_results=2)
    assert compactor.maybe_compact(memory) == "cleared"
    results = [m["content"][0]["content"] for m in memory.messages if m["role"] == "user" and isinstance(m["content"], list)]
    assert results[:2] == [CLEARED_PLACEHOLDER] * 2
    assert results[2:] == ["x" * 400] * 2
    # Tool calls are still visible, so the model knows what it already did.
    assert sum(1 for m in memory.messages if m["role"] == "assistant") == 4
    assert memory.compactions == 0


def test_stage_two_summarizes_and_keeps_recent_turns_verbatim():
    memory = ShortTermMemory("Find the total cost")
    for i in range(6):
        add_step(memory, i, result=f"value {i} " + "y" * 400, is_error=(i == 1))
    recent = memory.messages[-4:]
    compactor = Compactor(threshold_tokens=200, keep_recent_messages=4, notes=lambda: "[x] read files")
    assert compactor.maybe_compact(memory) == "summarized"

    assert memory.compactions == 1
    assert roles(memory) == ["user", "assistant", "user", "assistant", "user"]
    assert memory.messages[1:] == recent  # verbatim tail
    summary = memory.messages[0]["content"]
    assert summary.startswith(SUMMARY_HEADER)
    assert "Original task (verbatim):\nFind the total cost" in summary
    assert "[x] read files" in summary  # pinned notes survive compaction
    assert 'read_file({"path": "f0"})' in summary
    assert "Failed calls" in summary and '"f1"' in summary
    assert memory.token_estimate() < 600


def test_tail_never_starts_with_a_tool_result():
    memory = ShortTermMemory("task")
    for i in range(5):
        add_step(memory, i)
    Compactor(threshold_tokens=1, keep_recent_messages=3).maybe_compact(memory)
    assert memory.messages[1]["role"] == "assistant"
    assert roles(memory)[0] == "user"


def test_recompaction_merges_previous_summary():
    memory = ShortTermMemory("task")
    compactor = Compactor(threshold_tokens=1, keep_recent_messages=2)
    for i in range(4):
        add_step(memory, i)
    compactor.maybe_compact(memory)
    for i in range(4, 8):
        add_step(memory, i)
    compactor.maybe_compact(memory)
    assert memory.compactions == 2
    assert '"f0"' in memory.summary and '"f5"' in memory.summary
    assert memory.messages[0]["content"].count(SUMMARY_HEADER) == 1


def test_deterministic_summarizer_handles_empty_input():
    assert DeterministicSummarizer().summarize([], None) == "(nothing to summarize)"


def test_llm_summarizer_sends_transcript_and_previous_summary():
    llm = ScriptedLLM([text_turn("- learned that f0 = 3")])
    summary = LLMSummarizer(llm).summarize([{"role": "user", "content": "hello"}], previous="old notes")
    assert summary == "- learned that f0 = 3"
    sent = llm.requests[0]["messages"][0]["content"]
    assert "old notes" in sent and "hello" in sent
    assert llm.requests[0]["tools"] == []
