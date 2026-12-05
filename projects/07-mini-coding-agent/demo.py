"""Offline demo: fix the bug in sample_repo/ using a scripted fake model.

The demo copies sample_repo/ into a temporary workspace, so the committed
files are never modified. The fake "model" is a tiny policy that looks at the
last tool call and its result and decides what to do next, the way a real
model would. Because it only reads the conversation, it keeps working after
a resume or a compaction.
"""

from __future__ import annotations

import shutil
import tempfile
from itertools import count
from pathlib import Path

from agent import Agent, RunResult
from llm import LLM, ScriptedLLM
from permissions import PermissionGate, PermissionRequest
from session import SessionLog
from workspace import Workspace

SAMPLE_REPO = Path(__file__).parent / "sample_repo"
TASK = "The tests in this repo fail. Find the bug in the source code and fix it. Do not edit the tests."

BUGGY_LINE = "return sum(values) / (len(values) - 1)"
FIXED_LINE = "return sum(values) / len(values)"

_ids = count(1)


def _tool(name: str, **tool_input) -> dict:
    return {"type": "tool_use", "id": f"toolu_fake_{next(_ids):03d}", "name": name, "input": tool_input}


def _last_call(messages: list[dict]) -> tuple[str | None, str]:
    """Name of the last tool the model called, and the text of its result."""
    for i in range(len(messages) - 1, 0, -1):
        msg = messages[i]
        if msg["role"] != "assistant" or isinstance(msg["content"], str):
            continue
        uses = [b for b in msg["content"] if b["type"] == "tool_use"]
        if not uses:
            continue
        result = ""
        if i + 1 < len(messages) and isinstance(messages[i + 1]["content"], list):
            result = " ".join(
                str(b.get("content", "")) for b in messages[i + 1]["content"] if b["type"] == "tool_result"
            )
        return uses[-1]["name"], result
    return None, ""


# #region policy
def bugfix_policy(messages: list[dict]) -> list[dict]:
    """A hand-written stand-in for the model: explore, test, edit, re-test, stop."""
    last, result = _last_call(messages)
    if last is None:
        return [{"type": "text", "text": "Let me look at the repository."}, _tool("list_files", path=".")]
    if last == "list_files":
        return [_tool("read_file", path="stats.py")]
    if last == "read_file":
        return [{"type": "text", "text": "Run the tests first to see the failure."},
                _tool("run_command", command="pytest -q")]
    if last == "run_command" and "failed" in result:
        if BUGGY_LINE not in "".join(str(m["content"]) for m in messages):
            return [{"type": "text", "text": "Tests still fail and I have no further idea."}]
        return [{"type": "text", "text": "mean() divides by len - 1; it should divide by len."},
                _tool("edit_file", path="stats.py", old_string=BUGGY_LINE, new_string=FIXED_LINE)]
    if last == "edit_file":
        return [_tool("run_command", command="pytest -q")]
    return [{"type": "text", "text": "Fixed: mean() now divides by len(values). All tests pass."}]
# #endregion policy


def make_fake_llm() -> LLM:
    return ScriptedLLM(bugfix_policy)


def auto_approver(request: PermissionRequest) -> bool:
    print(f"  [approver] auto-approving {request.tool}({request.subject})")
    return True


# #region gate_config
def make_gate() -> PermissionGate:
    return PermissionGate(
        allow=["list_files", "read_file", "run_command(pytest*)"],
        ask=["edit_file", "write_file"],
        deny=["edit_file(test_*)", "write_file(test_*)", "read_file(.env*)"],
        approver=auto_approver,
    )
# #endregion gate_config


def copy_sample_repo(destination: Path) -> Path:
    workspace = destination / "workspace"
    shutil.copytree(SAMPLE_REPO, workspace, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    return workspace


# #region run_demo
def run_demo(llm: LLM | None = None, base_dir: Path | None = None) -> tuple[RunResult, Path, Path]:
    """Run the demo in two phases to show resume. Returns (result, workspace, log path)."""
    base = Path(base_dir) if base_dir else Path(tempfile.mkdtemp(prefix="mini-coding-agent-"))
    workspace = Workspace(copy_sample_repo(base))
    log_path = base / "session.jsonl"
    llm = llm or make_fake_llm()

    def say(line: str) -> None:
        print(f"  {line}")

    print(f"Workspace: {workspace.root}\nSession log: {log_path}\n")
    print("Phase 1: start with a tight budget of 3 model calls")
    first = Agent(llm, workspace, make_gate(), SessionLog(log_path), max_steps=3, on_event=say)
    result = first.start(TASK)

    print("\nPhase 2: a fresh Agent object resumes from the JSONL log")
    second = Agent(llm, workspace, make_gate(), SessionLog(log_path), max_steps=10, on_event=say)
    result = second.resume()
    print(f"\nStatus: {result.status}\nFinal answer: {result.final_text}")
    return result, workspace.root, log_path
# #endregion run_demo
