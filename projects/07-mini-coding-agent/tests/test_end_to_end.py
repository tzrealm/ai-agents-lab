from pathlib import Path

from agent import Agent
from demo import SAMPLE_REPO, TASK, make_fake_llm, make_gate, run_demo
from session import SessionLog, read_events
from workspace import Workspace


def test_demo_fixes_bug_in_temp_copy(tmp_path) -> None:
    original = (SAMPLE_REPO / "stats.py").read_text()
    result, workspace_root, log_path = run_demo(base_dir=tmp_path)

    assert result.status == "completed"
    assert "len(values)" in (workspace_root / "stats.py").read_text()
    assert Workspace(workspace_root).run_command("pytest -q").startswith("exit code 0")
    # The committed sample repo is untouched.
    assert (SAMPLE_REPO / "stats.py").read_text() == original

    events = read_events(log_path)
    kinds = [e["type"] for e in events]
    assert kinds.count("run_end") == 2  # phase 1 hit the budget, phase 2 resumed
    assert events[kinds.index("run_end")]["status"] == "max_steps"
    edits = [e for e in events if e["type"] == "permission" and e["tool"] == "edit_file"]
    assert edits and all(e["allowed"] for e in edits)


def test_gate_blocks_editing_tests(tmp_path, workspace) -> None:
    def cheat(messages):
        if len(messages) == 1:
            return [{"type": "tool_use", "id": "x1", "name": "write_file",
                     "input": {"path": "test_stats.py", "content": "def test_ok(): pass\n"}}]
        return [{"type": "text", "text": "gave up"}]

    from llm import ScriptedLLM

    agent = Agent(ScriptedLLM(cheat), workspace, make_gate(), SessionLog(tmp_path / "s.jsonl"))
    result = agent.start(TASK)
    assert result.status == "completed"
    assert "def test_ok" not in (workspace.root / "test_stats.py").read_text()
    denied = result.messages[2]["content"][0]
    assert denied["is_error"] and "Permission denied" in denied["content"]


def test_resume_after_crash_mid_tool_call(tmp_path, workspace) -> None:
    log_path = tmp_path / "s.jsonl"
    log = SessionLog(log_path)
    # Simulate a process that died after the model asked for a tool but before it ran.
    log.append("session_start", task=TASK, system="sys")
    log.append("user_message", text=TASK)
    log.append("assistant_message", stop_reason="tool_use", content=[
        {"type": "tool_use", "id": "lost1", "name": "list_files", "input": {"path": "."}}])

    agent = Agent(make_fake_llm(), workspace, make_gate(), SessionLog(log_path))
    result = agent.resume()
    assert result.status == "completed"
    events = read_events(log_path)
    repaired = next(e for e in events if e["type"] == "tool_results")
    assert repaired["content"][0]["tool_use_id"] == "lost1"
    assert repaired["content"][0]["is_error"]
