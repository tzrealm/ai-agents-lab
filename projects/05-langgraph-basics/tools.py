"""Tools for the agent: a tiny in-memory file workspace and a safe calculator.

Same idea as the stage 3 project (03-react-agent), written as LangChain tools so
LangGraph's prebuilt ``ToolNode`` can run them.
"""

from __future__ import annotations

import ast
import operator

from langchain_core.tools import BaseTool, tool

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
}


def safe_eval(expression: str) -> float:
    """Evaluate +, -, *, /, ** on numbers only. No names, no calls, no eval()."""

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.operand))
        raise ValueError(f"Unsupported expression: {expression!r}")

    return walk(ast.parse(expression, mode="eval").body)


# #region tools
def build_tools(files: dict[str, str]) -> list[BaseTool]:
    """Create tools bound to one workspace (a dict of filename -> text)."""

    @tool
    def read_file(path: str) -> str:
        """Read a text file from the workspace."""
        if path not in files:
            raise ValueError(f"No such file: {path}. Available: {sorted(files)}")
        return files[path]

    @tool
    def write_file(path: str, content: str) -> str:
        """Create or overwrite a text file in the workspace."""
        files[path] = content
        return f"Wrote {len(content)} characters to {path}."

    @tool
    def calculator(expression: str) -> str:
        """Evaluate an arithmetic expression, e.g. '420 + 3 * 95'."""
        return str(safe_eval(expression))

    return [read_file, write_file, calculator]
# #endregion tools
