"""Tools the agent can call, plus a registry that dispatches calls and turns failures into error results.

Each tool is a plain Python function plus the three fields the model sees:
`name`, `description`, and `input_schema` (JSON Schema). Tools signal a
recoverable problem by raising `ToolError` with a message written for the
model: what went wrong and what to try instead.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class ToolError(Exception):
    """A tool failure whose message is meant to be shown to the model."""


# #region tool-type
@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    func: Callable[..., str]

    def to_api(self) -> dict[str, Any]:
        """The definition sent to the model (Anthropic `tools` format)."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass(frozen=True)
class ToolResult:
    content: str
    is_error: bool = False


# #endregion tool-type


# --- calculator -------------------------------------------------------------

_BIN_OPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ToolError("Exponent too large (limit is 100). Split the calculation into smaller steps.")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    kind = {ast.Call: "function calls", ast.Name: "variable names"}.get(type(node), type(node).__name__)
    raise ToolError(
        f"Unsupported syntax ({kind}). Only numbers, parentheses and "
        "+ - * / // % ** are allowed; e.g. write an average as '(a + b) / 2'."
    )


def calculate(expression: str) -> str:
    """Safely evaluate an arithmetic expression (no names, no function calls)."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        raise ToolError(
            f"Could not parse {expression!r}. Use plain arithmetic such as '(3 + 4) * 12'; "
            "write multiplication explicitly with '*'."
        ) from None
    try:
        value = _eval_node(tree)
    except ZeroDivisionError:
        raise ToolError("Division by zero. Check the divisor and try again.") from None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


# --- weather (static data, no network) -------------------------------------

WEATHER_DATA: dict[str, dict[str, Any]] = {
    "paris": {"city": "Paris", "temp_c": 18.5, "condition": "light rain"},
    "tokyo": {"city": "Tokyo", "temp_c": 24.0, "condition": "sunny"},
    "beijing": {"city": "Beijing", "temp_c": 21.0, "condition": "clear"},
    "new york": {"city": "New York", "temp_c": 15.0, "condition": "cloudy"},
    "sydney": {"city": "Sydney", "temp_c": 12.5, "condition": "windy"},
}


def get_weather(city: str) -> str:
    """Look up current weather for a city in the static table."""
    record = WEATHER_DATA.get(city.strip().lower())
    if record is None:
        known = ", ".join(r["city"] for r in WEATHER_DATA.values())
        raise ToolError(f"No weather data for {city!r}. Known cities: {known}.")
    return f"{record['city']}: {record['temp_c']} °C, {record['condition']}"


# --- unit converter ---------------------------------------------------------

# Linear units: value_in_base = value * factor
_LINEAR_UNITS: dict[str, tuple[str, float]] = {
    "m": ("length", 1.0),
    "km": ("length", 1000.0),
    "mi": ("length", 1609.344),
    "ft": ("length", 0.3048),
    "kg": ("mass", 1.0),
    "lb": ("mass", 0.45359237),
}
_TEMPERATURE_UNITS = ("c", "f")
UNITS = [*_LINEAR_UNITS, *_TEMPERATURE_UNITS]


def convert_units(value: float, from_unit: str, to_unit: str) -> str:
    """Convert between length, mass, or temperature units."""
    src, dst = from_unit.lower(), to_unit.lower()
    for unit in (src, dst):
        if unit not in UNITS:
            raise ToolError(f"Unknown unit {unit!r}. Supported units: {', '.join(UNITS)}.")
    if src in _TEMPERATURE_UNITS or dst in _TEMPERATURE_UNITS:
        if not (src in _TEMPERATURE_UNITS and dst in _TEMPERATURE_UNITS):
            raise ToolError(f"Cannot convert {src!r} to {dst!r}: temperature only converts to temperature (c, f).")
        if src == dst:
            result = value
        elif src == "c":
            result = value * 9 / 5 + 32
        else:
            result = (value - 32) * 5 / 9
    else:
        (src_dim, src_factor), (dst_dim, dst_factor) = _LINEAR_UNITS[src], _LINEAR_UNITS[dst]
        if src_dim != dst_dim:
            raise ToolError(f"Cannot convert {src_dim} ({src}) to {dst_dim} ({dst}). Pick units of the same kind.")
        result = value * src_factor / dst_factor
    return f"{value:g} {src} = {round(result, 4):g} {dst}"


# #region definitions
CALCULATOR = Tool(
    name="calculator",
    description=(
        "Evaluate an arithmetic expression and return the numeric result. "
        "Use this for any non-trivial arithmetic instead of computing in your head. "
        "Supports numbers, parentheses and the operators + - * / // % **. "
        "It does not support variables, functions (sqrt, sin) or units."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "Arithmetic expression, e.g. '(3 + 4) * 12' or '2 ** 10'.",
            }
        },
        "required": ["expression"],
        "additionalProperties": False,
    },
    func=calculate,
)

WEATHER = Tool(
    name="get_weather",
    description=(
        "Get the current weather (temperature in Celsius and a short condition) for one city. "
        "Call it once per city; independent cities can be requested in parallel. "
        "Only a fixed set of demo cities is available; an unknown city returns an error "
        "that lists the known ones."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "City name in English, e.g. 'Paris'."}
        },
        "required": ["city"],
        "additionalProperties": False,
    },
    func=get_weather,
)

UNIT_CONVERTER = Tool(
    name="convert_units",
    description=(
        "Convert a numeric value between units of the same kind: length (m, km, mi, ft), "
        "mass (kg, lb) or temperature (c, f). Returns a line like '18.5 c = 65.3 f'. "
        "Converting between different kinds (e.g. km to kg) returns an error."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "value": {"type": "number", "description": "The number to convert."},
            "from_unit": {"type": "string", "enum": UNITS, "description": "Unit of `value`."},
            "to_unit": {"type": "string", "enum": UNITS, "description": "Target unit."},
        },
        "required": ["value", "from_unit", "to_unit"],
        "additionalProperties": False,
    },
    func=convert_units,
)

DEFAULT_TOOLS = [CALCULATOR, WEATHER, UNIT_CONVERTER]
# #endregion definitions


# #region registry
class ToolRegistry:
    """Maps tool names to tools and executes calls without ever raising."""

    def __init__(self, tools: list[Tool]) -> None:
        self._tools = {t.name: t for t in tools}

    def definitions(self) -> list[dict[str, Any]]:
        return [t.to_api() for t in self._tools.values()]

    def execute(self, name: str, tool_input: dict[str, Any]) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            known = ", ".join(self._tools)
            return ToolResult(f"Unknown tool {name!r}. Available tools: {known}.", is_error=True)

        required = tool.input_schema.get("required", [])
        missing = [key for key in required if key not in tool_input]
        if missing:
            return ToolResult(f"Missing required parameter(s): {', '.join(missing)}.", is_error=True)
        allowed = tool.input_schema.get("properties", {})
        extra = [key for key in tool_input if key not in allowed]
        if extra:
            return ToolResult(
                f"Unexpected parameter(s): {', '.join(extra)}. Allowed: {', '.join(allowed)}.",
                is_error=True,
            )

        try:
            return ToolResult(tool.func(**tool_input))
        except ToolError as exc:
            return ToolResult(str(exc), is_error=True)
        except Exception as exc:  # unexpected bug: report it, don't crash the loop
            return ToolResult(f"Internal error in {name}: {type(exc).__name__}: {exc}", is_error=True)


# #endregion registry
