"""Deterministic fake LLMs for offline demos and tests.

`FakeResearchLLM` plays every role (planner, worker, writer, evaluator, reviser) by
recognizing the system prompt and reading the tagged user message. Its output depends
only on its input, so it is safe to call from several worker threads at once.
`ScriptedLLM` replays a fixed list of responses for single-loop unit tests.
"""

from __future__ import annotations

import copy
import json
import re
import threading
from dataclasses import dataclass

from llm import LLMResponse, TextBlock, ToolUseBlock
from prompts import (
    EVALUATOR_SYSTEM,
    PLANNER_SYSTEM,
    REVISER_SYSTEM,
    WORKER_SYSTEM,
    WRITER_SYSTEM,
)

ROLES = {
    PLANNER_SYSTEM: "planner",
    WORKER_SYSTEM: "worker",
    WRITER_SYSTEM: "writer",
    EVALUATOR_SYSTEM: "evaluator",
    REVISER_SYSTEM: "reviser",
}

DEFAULT_ANGLES = [
    ("Benefits", "Find when and why this approach helps.", "benefit breadth independent parallel speed"),
    ("Costs and risks", "Find the costs and failure modes.", "token cost coordination conflict"),
    ("Quality control", "Find how to check and approve the result.", "evaluator review approval criteria"),
]

RECOMMENDATION_HEADING = "## Recommendation"


@dataclass
class CallRecord:
    role: str
    system: str
    messages: list[dict]
    tools: list[dict] | None


def _tag(text: str, name: str) -> str:
    match = re.search(rf"<{name}[^>]*>(.*?)</{name}>", text, re.S)
    return match.group(1).strip() if match else ""


def _first_user_text(messages: list[dict]) -> str:
    content = messages[0]["content"]
    return content if isinstance(content, str) else ""


class FakeResearchLLM:
    def __init__(self, angles: list[tuple[str, str, str]] | None = None, strict_evaluator: bool = False) -> None:
        self.angles = angles or DEFAULT_ANGLES
        self.strict_evaluator = strict_evaluator  # never approves: exercises the round cap
        self.calls: list[CallRecord] = []
        self._lock = threading.Lock()

    def create(self, *, system: str, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        role = ROLES.get(system, "unknown")
        with self._lock:
            self.calls.append(CallRecord(role, system, copy.deepcopy(messages), tools))
        handler = getattr(self, f"_{role}", None)
        if handler is None:
            return LLMResponse([TextBlock("I don't know this role.")], "end_turn")
        return handler(messages)

    def calls_for(self, role: str) -> list[CallRecord]:
        return [c for c in self.calls if c.role == role]

    # --- roles -----------------------------------------------------------

    def _planner(self, messages: list[dict]) -> LLMResponse:
        question = _tag(_first_user_text(messages), "question")
        plan = [
            {"id": f"s{n}", "title": title, "objective": f"{objective} Question: {question}", "query": terms}
            for n, (title, objective, terms) in enumerate(self.angles, start=1)
        ]
        return LLMResponse([TextBlock(json.dumps(plan))], "end_turn")

    def _worker(self, messages: list[dict]) -> LLMResponse:
        last = messages[-1]["content"]
        if isinstance(last, str):  # first turn: search with the suggested query
            subtask_id = re.search(r'<subtask id="([^"]+)"', last).group(1)
            query = _tag(last, "suggested_query")
            call = ToolUseBlock(id=f"toolu_{subtask_id}_1", name="search_corpus", input={"query": query, "k": 3})
            return LLMResponse([TextBlock("Searching the corpus."), call], "tool_use")
        # Later turn: turn search results into cited bullet notes.
        bullets = []
        for block in last:
            if block.get("is_error"):
                continue
            for line in block["content"].splitlines():
                match = re.match(r"\[([^\]]+)\] [^:]+: (.+)", line)
                if match:
                    first_sentence = match.group(2).split(". ")[0].rstrip(".") + "."
                    bullets.append(f"- {first_sentence} [{match.group(1)}]")
        return LLMResponse([TextBlock("\n".join(bullets) or "- No evidence found.")], "end_turn")

    def _writer(self, messages: list[dict]) -> LLMResponse:
        text = _first_user_text(messages)
        sections = [
            f"## {title}\n{notes.strip()}"
            for title, notes in re.findall(r'<finding id="[^"]+" title="([^"]+)">(.*?)</finding>', text, re.S)
        ]
        draft = f"# Research brief\n\n> {_tag(text, 'question')}\n\n" + "\n\n".join(sections)
        return LLMResponse([TextBlock(draft)], "end_turn")

    def _evaluator(self, messages: list[dict]) -> LLMResponse:
        text = _first_user_text(messages)
        draft = _tag(text, "draft")
        sources = {s.strip() for s in _tag(text, "sources").split(",") if s.strip()}
        issues = []
        if RECOMMENDATION_HEADING not in draft:
            issues.append(f"Missing a '{RECOMMENDATION_HEADING}' section that answers the question directly.")
        for line in draft.splitlines():
            if line.startswith("- ") and not re.search(r"\[[^\]]+\]\s*$", line):
                issues.append(f"Uncited bullet: {line[:60]}")
        unknown = set(re.findall(r"\[([a-z0-9-]+)\]", draft)) - sources
        if unknown:
            issues.append(f"Cites unknown sources: {', '.join(sorted(unknown))}")
        if self.strict_evaluator:
            issues.append("Strict mode: go deeper on every section.")
        verdict = {"approved": not issues, "issues": issues}
        return LLMResponse([TextBlock(json.dumps(verdict))], "end_turn")

    def _reviser(self, messages: list[dict]) -> LLMResponse:
        text = _first_user_text(messages)
        draft = _tag(text, "draft")
        issues = _tag(text, "issues")
        lines = [ln for ln in draft.splitlines() if not (ln.startswith("- ") and "[" not in ln)]
        draft = "\n".join(lines)
        if "Recommendation" in issues and RECOMMENDATION_HEADING not in draft:
            cited = list(dict.fromkeys(re.findall(r"\[([a-z0-9-]+)\]", draft)))[:2]
            refs = "".join(f"[{c}]" for c in cited)
            draft += (
                f"\n\n{RECOMMENDATION_HEADING}\n"
                "- Start with one agent; split into parallel subagents only when the subtasks are "
                f"independent and the question is valuable enough to pay for the extra tokens. {refs}"
            )
        if "Strict mode" in issues:
            revision = len(self.calls_for("reviser"))
            draft += f"\n\n_Revision {revision}: expanded per reviewer feedback._"
        return LLMResponse([TextBlock(draft)], "end_turn")


class ScriptedLLM:
    """Replays a fixed list of responses in order and records every call."""

    def __init__(self, responses: list[LLMResponse]) -> None:
        self.responses = list(responses)
        self.calls: list[CallRecord] = []

    def create(self, *, system: str, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        self.calls.append(CallRecord(ROLES.get(system, "unknown"), system, copy.deepcopy(messages), tools))
        if not self.responses:
            raise AssertionError("ScriptedLLM ran out of responses")
        return self.responses.pop(0)
