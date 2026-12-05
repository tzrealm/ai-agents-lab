"""Workspace-confined file and shell tools.

Every path the model supplies is resolved against a single workspace root.
Anything that resolves outside the root (``..``, absolute paths, symlinks that
point elsewhere) is rejected *before* any file is touched.

Commands run without a shell, only if their first word is on an allowlist,
with the workspace as the working directory and a hard timeout.
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


class ToolError(Exception):
    """A tool failed in a way the model should see and can react to."""


# The harness, not the model, decides what each allowed command name runs.
# Mapping "pytest" to the current interpreter avoids depending on PATH.
DEFAULT_ALLOWED_COMMANDS: dict[str, list[str]] = {
    "pytest": [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"],
    "ls": ["ls"],
}

MAX_OUTPUT_CHARS = 4000


# #region confinement
@dataclass
class Workspace:
    root: Path
    allowed_commands: dict[str, list[str]] = field(
        default_factory=lambda: dict(DEFAULT_ALLOWED_COMMANDS)
    )
    command_timeout: float = 30.0

    def __post_init__(self) -> None:
        self.root = Path(self.root).resolve()
        if not self.root.is_dir():
            raise ValueError(f"Workspace root does not exist: {self.root}")

    def resolve(self, relative_path: str) -> Path:
        """Map a model-supplied path to an absolute path inside the workspace.

        ``Path.resolve()`` follows symlinks and collapses ``..``, so checking the
        *resolved* path catches both traversal and symlink escapes.
        """
        if not relative_path or "\x00" in relative_path:
            raise ToolError("Path must be a non-empty string.")
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise ToolError(f"Absolute paths are not allowed: {relative_path}")
        resolved = (self.root / candidate).resolve()
        if not resolved.is_relative_to(self.root):
            raise ToolError(f"Path escapes the workspace: {relative_path}")
        return resolved
    # #endregion confinement

    # ----- file tools -------------------------------------------------------

    def read_file(self, path: str) -> str:
        target = self.resolve(path)
        if not target.is_file():
            raise ToolError(f"No such file: {path}")
        return target.read_text(encoding="utf-8")

    def write_file(self, path: str, content: str) -> str:
        target = self.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} characters to {path}."

    # #region edit
    def edit_file(self, path: str, old_string: str, new_string: str) -> str:
        """Replace exactly one occurrence of ``old_string``.

        Requiring a unique match forces the model to quote enough context, and
        an error (not a silent no-op) tells it to re-read the file.
        """
        target = self.resolve(path)
        if not target.is_file():
            raise ToolError(f"No such file: {path}")
        text = target.read_text(encoding="utf-8")
        count = text.count(old_string) if old_string else 0
        if count == 0:
            raise ToolError("old_string was not found. Re-read the file and copy the text exactly.")
        if count > 1:
            raise ToolError(f"old_string appears {count} times. Include more surrounding context.")
        target.write_text(text.replace(old_string, new_string, 1), encoding="utf-8")
        return f"Edited {path}."
    # #endregion edit

    def list_files(self, path: str = ".") -> str:
        base = self.resolve(path)
        if not base.is_dir():
            raise ToolError(f"Not a directory: {path}")
        entries = sorted(
            p.relative_to(self.root).as_posix() + ("/" if p.is_dir() else "")
            for p in base.rglob("*")
            if "__pycache__" not in p.parts
        )
        return "\n".join(entries) or "(empty)"

    # ----- shell tool -------------------------------------------------------

    # #region run_command
    def run_command(self, command: str) -> str:
        """Run an allowlisted command inside the workspace, without a shell."""
        try:
            argv = shlex.split(command)
        except ValueError as exc:
            raise ToolError(f"Could not parse command: {exc}") from exc
        if not argv:
            raise ToolError("Empty command.")
        name, args = argv[0], argv[1:]
        if name not in self.allowed_commands:
            allowed = ", ".join(sorted(self.allowed_commands))
            raise ToolError(f"Command '{name}' is not allowed. Allowed: {allowed}")
        for arg in args:  # cheap defense in depth; a real harness adds an OS sandbox
            if arg.startswith("/") or ".." in Path(arg).parts:
                raise ToolError(f"Argument points outside the workspace: {arg}")
        try:
            proc = subprocess.run(
                self.allowed_commands[name] + args,
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=self.command_timeout,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            raise ToolError(f"Command timed out after {self.command_timeout:g}s: {command}") from exc
        output = (proc.stdout + proc.stderr)[-MAX_OUTPUT_CHARS:]
        return f"exit code {proc.returncode}\n{output}"
    # #endregion run_command
