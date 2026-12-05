"""Tool schemas the model sees, and the dispatcher the harness runs.

Capability (what a tool *can* do) lives here and in ``workspace.py``.
Permission (whether this particular call *may* run) lives in ``permissions.py``.
"""

from __future__ import annotations

from workspace import ToolError, Workspace

# Anthropic-style tool definitions: name, description, input_schema.
TOOL_SCHEMAS: list[dict] = [
    {
        "name": "list_files",
        "description": "List files under a directory of the workspace (recursive).",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Directory, default '.'"}},
        },
    },
    {
        "name": "read_file",
        "description": "Read a UTF-8 text file from the workspace.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Create or overwrite a text file in the workspace.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"],
        },
    },
    {
        "name": "edit_file",
        "description": (
            "Replace exactly one occurrence of old_string with new_string in a file. "
            "Fails if old_string is missing or appears more than once."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_string": {"type": "string"},
                "new_string": {"type": "string"},
            },
            "required": ["path", "old_string", "new_string"],
        },
    },
    {
        "name": "run_command",
        "description": (
            "Run an allowlisted command (for example 'pytest -q') in the workspace root. "
            "No shell: pipes, redirects and && are not interpreted."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
]


def permission_subject(name: str, tool_input: dict) -> str:
    """The string permission rules match against for one call."""
    if name == "run_command":
        return str(tool_input.get("command", ""))
    return str(tool_input.get("path", "."))


def execute_tool(workspace: Workspace, name: str, tool_input: dict) -> tuple[str, bool]:
    """Run one tool call. Returns (content, is_error); never raises ToolError."""
    handlers = {
        "list_files": lambda: workspace.list_files(tool_input.get("path", ".")),
        "read_file": lambda: workspace.read_file(tool_input["path"]),
        "write_file": lambda: workspace.write_file(tool_input["path"], tool_input["content"]),
        "edit_file": lambda: workspace.edit_file(
            tool_input["path"], tool_input["old_string"], tool_input["new_string"]
        ),
        "run_command": lambda: workspace.run_command(tool_input["command"]),
    }
    if name not in handlers:
        return f"Unknown tool: {name}", True
    try:
        return handlers[name](), False
    except ToolError as exc:
        return f"Error: {exc}", True
    except KeyError as exc:
        return f"Error: missing required argument {exc}", True
