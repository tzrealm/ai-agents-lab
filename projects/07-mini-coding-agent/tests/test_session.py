import json

from agent import Agent
from compaction import apply_compaction, choose_cut, simple_summarizer
from llm import ScriptedLLM
from permissions import PermissionGate
from session import INTERRUPTED_RESULT, SessionLog, read_events, rebuild_messages


def tool_use(i: int, name: str = "list_files", **inp) -> dict:
    return {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}


def test_log_is_append_only_jsonl(tmp_path) -> None:
    path = tmp_path / "s.jsonl"
    log = SessionLog(path)
    log.append("session_start", task="t", system="s")
    first_line = path.read_text().splitlines()[0]
    log.append("user_message", text="t")
    # Reopening continues the sequence and never rewrites earlier lines.
    log2 = SessionLog(path)
    log2.append("run_end", status="completed", steps=0)
    lines = path.read_text().splitlines()
    assert lines[0] == first_line
    assert [json.loads(line)["seq"] for line in lines] == [0, 1, 2]


def test_torn_last_line_is_ignored(tmp_path) -> None:
    path = tmp_path / "s.jsonl"
    SessionLog(path).append("user_message", text="hi")
    with path.open("a") as f:
        f.write('{"seq": 1, "type": "assis')  # crash mid-write
    assert len(read_events(path)) == 1


def test_rebuild_repairs_dangling_tool_use() -> None:
    events = [
        {"type": "user_message", "text": "task"},
        {"type": "assistant_message", "content": [tool_use(1)], "stop_reason": "tool_use"},
    ]
    messages = rebuild_messages(events)
    assert messages[-1]["role"] == "user"
    result = messages[-1]["content"][0]
    assert result["tool_use_id"] == "t1" and result["is_error"]
    assert result["content"] == INTERRUPTED_RESULT


def test_rebuild_replays_interjections_and_compaction() -> None:
    events = [{"type": "user_message", "text": "task"}]
    for i in range(4):
        events.append({"type": "assistant_message", "content": [tool_use(i)], "stop_reason": "tool_use"})
        events.append({"type": "tool_results", "content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "content": f"r{i}", "is_error": False}]})
    events.append({"type": "interjection", "text": "also check the README"})
    messages = rebuild_messages(events)
    assert messages[-1]["content"][-1] == {"type": "text", "text": "also check the README"}

    cut = choose_cut(messages, keep_last=3)
    assert messages[cut]["role"] == "assistant"
    summary = simple_summarizer(messages[1:cut])
    events.append({"type": "compaction", "summary": summary, "keep_from": cut})
    replayed = rebuild_messages(events)
    assert replayed == apply_compaction(messages, summary, cut)
    assert replayed[0]["content"].startswith("task")
    assert "Summary of earlier work" in replayed[0]["content"]
    assert len(replayed) < len(messages)


def test_agent_compacts_when_context_is_large(tmp_path, workspace) -> None:
    def policy(messages):
        n = sum(1 for m in messages if m["role"] == "assistant")
        if n >= 6:
            return [{"type": "text", "text": "done"}]
        return [tool_use(100 + len(messages), "read_file", path="stats.py")]

    log = SessionLog(tmp_path / "s.jsonl")
    agent = Agent(ScriptedLLM(policy), workspace, PermissionGate(allow=["read_file"]), log,
                  max_context_chars=1500, keep_last=2)
    result = agent.start("read stats.py a few times")
    events = read_events(log.path)
    assert any(e["type"] == "compaction" for e in events)
    # The log replays to exactly the context the agent ended with.
    assert rebuild_messages(events) == result.messages


def test_interjection_and_cancel(tmp_path, workspace) -> None:
    agent_ref = {}

    def policy(messages):
        last = messages[-1]["content"]
        texts = [b["text"] for b in last if isinstance(last, list) and b["type"] == "text"]
        if "please stop" in texts:
            agent_ref["agent"].cancel()
        return [tool_use(len(messages), "list_files", path="."), tool_use(len(messages) + 1, "list_files")]

    log = SessionLog(tmp_path / "s.jsonl")
    agent = Agent(ScriptedLLM(policy), workspace, PermissionGate(allow=["list_files"]), log, max_steps=5)
    agent_ref["agent"] = agent
    agent.interject("please stop")  # delivered before the first model call
    result = agent.start("explore")
    assert result.status == "cancelled"
    events = read_events(log.path)
    assert any(e["type"] == "interjection" for e in events)
    cancelled = [b for b in events[-2]["content"] if b["is_error"]]
    assert len(cancelled) == 2  # both tool calls got a result, so the log stays valid
