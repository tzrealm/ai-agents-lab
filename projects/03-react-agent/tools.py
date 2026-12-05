"""Tools the agent can call: a calculator, a tiny in-memory file system, and a todo list."""

from __future__ import annotations

import ast
import json
import operator
from dataclasses import dataclass, field
from typing import Any, Callable


class ToolError(Exception):
    """Raised by a tool to report a recoverable error back to the model."""


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    fn: Callable[..., str]

    def spec(self) -> dict[str, Any]:
        """The definition sent to the model: name, description, JSON schema."""
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


# #region registry
class ToolRegistry:
    def __init__(self, tools: list[Tool]) -> None:
        self.tools = {t.name: t for t in tools}

    def specs(self) -> list[dict[str, Any]]:
        return [t.spec() for t in self.tools.values()]

    def execute(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
        """Run a tool. Returns (content, is_error). Errors become feedback, never crashes."""
        tool = self.tools.get(name)
        if tool is None:
            return f"Unknown tool '{name}'. Available: {', '.join(self.tools)}", True
        try:
            return tool.fn(**tool_input), False
        except ToolError as exc:
            return f"Error: {exc}", True
        except TypeError as exc:  # wrong or missing arguments
            return f"Error: bad arguments for {name}: {exc}", True
# #endregion registry


# ---------------------------------------------------------------------------
# Calculator: safe arithmetic via the AST (no eval)
# ---------------------------------------------------------------------------

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ToolError("only numbers and + - * / % ** ( ) are allowed")


def calculate(expression: str) -> str:
    try:
        tree = ast.parse(expression, mode="eval")
        result = _eval(tree.body)
    except SyntaxError as exc:
        raise ToolError(f"invalid expression: {exc.msg}") from exc
    except ZeroDivisionError as exc:
        raise ToolError("division by zero") from exc
    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return str(result)


# ---------------------------------------------------------------------------
# A tiny in-memory file system (the agent's "environment")
# ---------------------------------------------------------------------------


@dataclass
class MemoryFS:
    files: dict[str, str] = field(default_factory=dict)

    def list_files(self) -> str:
        return "\n".join(f"{path} ({len(text)} chars)" for path, text in sorted(self.files.items())) or "(empty)"

    def read_file(self, path: str) -> str:
        if path not in self.files:
            raise ToolError(f"no such file '{path}'. Use list_files to see what exists.")
        return self.files[path]

    def write_file(self, path: str, content: str) -> str:
        self.files[path] = content
        return f"Wrote {len(content)} chars to {path}"


# ---------------------------------------------------------------------------
# Todo list: explicit planning the model can read and update
# ---------------------------------------------------------------------------

# #region todo
TODO_STATUSES = ("pending", "in_progress", "completed")


@dataclass
class TodoList:
    items: list[dict[str, str]] = field(default_factory=list)

    def write(self, todos: list[dict[str, str]]) -> str:
        """Replace the whole list. Sending the full list each time keeps it simple and idempotent."""
        for item in todos:
            if not str(item.get("content", "")).strip():
                raise ToolError("every todo needs non-empty 'content'")
            if item.get("status") not in TODO_STATUSES:
                raise ToolError(f"status must be one of {TODO_STATUSES}, got {item.get('status')!r}")
        if sum(item["status"] == "in_progress" for item in todos) > 1:
            raise ToolError("at most one todo can be in_progress at a time")
        self.items = [{"content": item["content"], "status": item["status"]} for item in todos]
        return "Todo list updated:\n" + self.render()

    def render(self) -> str:
        marks = {"pending": "[ ]", "in_progress": "[~]", "completed": "[x]"}
        return "\n".join(f"{marks[i['status']]} {i['content']}" for i in self.items) or "(no todos)"

    def all_done(self) -> bool:
        return bool(self.items) and all(i["status"] == "completed" for i in self.items)
# #endregion todo


def build_tools(fs: MemoryFS, todos: TodoList) -> ToolRegistry:
    return ToolRegistry(
        [
            Tool(
                "calculator",
                "Evaluate an arithmetic expression, e.g. '1200 * 3 + 450'. "
                "Supports + - * / % ** and parentheses. Use this instead of doing math in your head.",
                {
                    "type": "object",
                    "properties": {"expression": {"type": "string", "description": "Arithmetic expression"}},
                    "required": ["expression"],
                },
                calculate,
            ),
            Tool(
                "list_files",
                "List all files in the workspace with their sizes.",
                {"type": "object", "properties": {}},
                fs.list_files,
            ),
            Tool(
                "read_file",
                "Read a file from the workspace. Returns the full text.",
                {
                    "type": "object",
                    "properties": {"path": {"type": "string", "description": "File path, e.g. 'notes/a.md'"}},
                    "required": ["path"],
                },
                fs.read_file,
            ),
            Tool(
                "write_file",
                "Create or overwrite a file in the workspace.",
                {
                    "type": "object",
                    "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                    "required": ["path", "content"],
                },
                fs.write_file,
            ),
            Tool(
                "todo_write",
                "Create or update your task plan. Always send the FULL list. Use it for tasks with "
                "3+ steps: write the plan first, mark one item in_progress while working on it, and "
                "mark items completed as soon as they are done.",
                {
                    "type": "object",
                    "properties": {
                        "todos": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "content": {"type": "string"},
                                    "status": {"type": "string", "enum": list(TODO_STATUSES)},
                                },
                                "required": ["content", "status"],
                            },
                        }
                    },
                    "required": ["todos"],
                },
                todos.write,
            ),
        ]
    )


def to_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)
