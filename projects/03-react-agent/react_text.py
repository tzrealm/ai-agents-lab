"""Text-parsed ReAct, the way the original paper's prompts worked.

Before native tool calling, the model wrote plain text like::

    Thought: I need the population of Paris.
    Action: search
    Action Input: {"query": "population of Paris"}

and the harness parsed it with regexes, ran the tool, and appended
``Observation: ...`` to the prompt. This module exists only to contrast that
approach with native tool calling (used everywhere else in this project).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

# #region parse
_ACTION = re.compile(r"Action:\s*(?P<name>[\w-]+)\s*\nAction Input:\s*(?P<input>.+?)\s*$", re.S)
_FINAL = re.compile(r"Final Answer:\s*(?P<answer>.+)", re.S)


@dataclass
class ParsedStep:
    thought: str
    action: str | None = None
    action_input: dict[str, Any] | None = None
    final_answer: str | None = None
    error: str | None = None


def parse_react(text: str) -> ParsedStep:
    """Parse one ReAct-formatted completion. Fragile by design: that's the lesson."""
    thought = text.split("\n", 1)[0].removeprefix("Thought:").strip()
    if final := _FINAL.search(text):
        return ParsedStep(thought, final_answer=final["answer"].strip())
    if not (match := _ACTION.search(text)):
        return ParsedStep(thought, error="No 'Action:' / 'Action Input:' or 'Final Answer:' found")
    try:
        action_input = json.loads(match["input"])
    except json.JSONDecodeError as exc:
        return ParsedStep(thought, action=match["name"], error=f"Action Input is not valid JSON: {exc.msg}")
    return ParsedStep(thought, action=match["name"], action_input=action_input)
# #endregion parse
