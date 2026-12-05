import os
import sys

import pytest

from workspace import ToolError, Workspace


@pytest.mark.parametrize("bad", ["../outside.txt", "sub/../../outside.txt", "/etc/passwd", ""])
def test_path_traversal_is_rejected(workspace: Workspace, bad: str) -> None:
    with pytest.raises(ToolError):
        workspace.read_file(bad)
    with pytest.raises(ToolError):
        workspace.write_file(bad, "x")


def test_symlink_escape_is_rejected(workspace: Workspace, tmp_path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    os.symlink(secret, workspace.root / "link.txt")
    with pytest.raises(ToolError, match="escapes"):
        workspace.read_file("link.txt")


def test_write_and_read_inside_workspace(workspace: Workspace) -> None:
    workspace.write_file("notes/todo.txt", "hello")
    assert workspace.read_file("notes/todo.txt") == "hello"
    assert "notes/todo.txt" in workspace.list_files()


def test_edit_requires_unique_match(workspace: Workspace) -> None:
    workspace.write_file("a.txt", "x = 1\nx = 1\n")
    with pytest.raises(ToolError, match="2 times"):
        workspace.edit_file("a.txt", "x = 1", "x = 2")
    with pytest.raises(ToolError, match="not found"):
        workspace.edit_file("a.txt", "y = 1", "y = 2")
    workspace.edit_file("a.txt", "x = 1\nx = 1", "x = 1\nx = 2")
    assert workspace.read_file("a.txt") == "x = 1\nx = 2\n"


def test_command_not_on_allowlist_is_rejected(workspace: Workspace) -> None:
    with pytest.raises(ToolError, match="not allowed"):
        workspace.run_command("rm -rf .")
    with pytest.raises(ToolError, match="not allowed"):
        workspace.run_command("curl https://example.com")


def test_command_arguments_cannot_leave_workspace(workspace: Workspace) -> None:
    with pytest.raises(ToolError, match="outside"):
        workspace.run_command("ls /etc")
    with pytest.raises(ToolError, match="outside"):
        workspace.run_command("ls ../")


def test_shell_syntax_is_not_interpreted(workspace: Workspace) -> None:
    # Without a shell, "&&" is just an argument to ls, so nothing else runs.
    out = workspace.run_command("ls && rm -rf .")
    assert "exit code 0" not in out
    assert (workspace.root / "stats.py").exists()


def test_command_timeout(tmp_path) -> None:
    sleeper = [sys.executable, "-c", "import sys, time; time.sleep(float(sys.argv[1]))"]
    ws = Workspace(tmp_path, allowed_commands={"sleep": sleeper}, command_timeout=0.5)
    with pytest.raises(ToolError, match="timed out"):
        ws.run_command("sleep 5")
    assert ws.run_command("sleep 0").startswith("exit code 0")


def test_pytest_runs_in_workspace(workspace: Workspace) -> None:
    out = workspace.run_command("pytest -q")
    assert out.startswith("exit code 1")
    assert "2 failed" in out
