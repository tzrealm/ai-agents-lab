"""Graders: each one checks one aspect of a trial and returns a GradeResult.

- Outcome graders look at the final answer: exact match, numeric tolerance,
  must / must-not contain.
- Trajectory graders look at what the agent did: required / forbidden tools,
  call order, step budget.
- The LLM-as-judge grader asks a judge model to apply a rubric.

A trial passes only if every grader configured for its case passes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from agent import AgentResult, extract_answer


@dataclass
class GradeResult:
    grader: str
    passed: bool
    reason: str = ""


class Grader(Protocol):
    name: str

    def grade(self, question: str, result: AgentResult) -> GradeResult: ...


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower().rstrip("."))


# #region outcome
class ExactMatch:
    name = "exact"

    def __init__(self, expected: str):
        self.expected = str(expected)

    def grade(self, question: str, result: AgentResult) -> GradeResult:
        got = extract_answer(result.final_text)
        ok = _normalize(got) == _normalize(self.expected)
        return GradeResult(self.name, ok, "" if ok else f"expected {self.expected!r}, got {got!r}")


class NumericTolerance:
    name = "numeric"

    def __init__(self, expected: float, abs_tol: float = 1e-6, rel_tol: float = 0.0):
        self.expected, self.abs_tol, self.rel_tol = float(expected), abs_tol, rel_tol

    def grade(self, question: str, result: AgentResult) -> GradeResult:
        got = extract_answer(result.final_text).replace("$", "").replace(",", "")
        try:
            value = float(got)
        except ValueError:
            return GradeResult(self.name, False, f"answer {got!r} is not a number")
        tol = max(self.abs_tol, self.rel_tol * abs(self.expected))
        ok = abs(value - self.expected) <= tol
        return GradeResult(self.name, ok, "" if ok else f"expected {self.expected}±{tol:g}, got {value}")


class Contains:
    """Checks the whole final text (not just the ANSWER line)."""

    name = "contains"

    def __init__(self, must: list[str] | None = None, must_not: list[str] | None = None):
        self.must, self.must_not = must or [], must_not or []

    def grade(self, question: str, result: AgentResult) -> GradeResult:
        text = result.final_text.lower()
        missing = [s for s in self.must if s.lower() not in text]
        present = [s for s in self.must_not if s.lower() in text]
        ok = not missing and not present
        reason = "; ".join(filter(None, [missing and f"missing {missing}", present and f"forbidden {present}"]))
        return GradeResult(self.name, ok, reason)
# #endregion outcome


# #region trajectory
class ToolCalls:
    """Trajectory checks: which tools were called, in what order, within what budget."""

    name = "tools"

    def __init__(
        self,
        required: list[str] | None = None,
        forbidden: list[str] | None = None,
        in_order: bool = False,
        max_steps: int | None = None,
    ):
        self.required, self.forbidden = required or [], forbidden or []
        self.in_order, self.max_steps = in_order, max_steps

    def grade(self, question: str, result: AgentResult) -> GradeResult:
        called = [c.name for c in result.tool_calls]
        problems = []
        missing = [t for t in self.required if t not in called]
        if missing:
            problems.append(f"missing tool calls {missing}")
        bad = [t for t in self.forbidden if t in called]
        if bad:
            problems.append(f"forbidden tool calls {bad}")
        if self.in_order and not missing and not _is_subsequence(self.required, called):
            problems.append(f"expected order {self.required}, got {called}")
        if self.max_steps is not None and result.steps > self.max_steps:
            problems.append(f"{result.steps} steps > budget {self.max_steps}")
        return GradeResult(self.name, not problems, "; ".join(problems))


def _is_subsequence(needle: list[str], haystack: list[str]) -> bool:
    it = iter(haystack)
    return all(any(h == n for h in it) for n in needle)
# #endregion trajectory


# #region judge
class JudgeModel(Protocol):
    model_name: str

    def complete(self, prompt: str) -> str: ...


JUDGE_TEMPLATE = """You are grading an AI assistant's answer against a rubric.

<question>
{question}
</question>

<answer>
{answer}
</answer>

<rubric>
{rubric}
</rubric>

Judge only against the rubric. Do not reward length or confident tone.
Reply with JSON only: {{"reason": "<one sentence>", "verdict": "pass" | "fail"}}"""


class LLMJudge:
    """LLM-as-judge with a rubric. Unparseable judge output counts as a failure."""

    name = "llm_judge"

    def __init__(self, rubric: str, judge: JudgeModel):
        self.rubric, self.judge = rubric, judge

    def grade(self, question: str, result: AgentResult) -> GradeResult:
        prompt = JUDGE_TEMPLATE.format(question=question, answer=result.final_text, rubric=self.rubric)
        raw = self.judge.complete(prompt)
        verdict = parse_verdict(raw)
        if verdict is None:
            return GradeResult(self.name, False, f"unparseable judge output: {raw[:80]!r}")
        return GradeResult(self.name, verdict["verdict"] == "pass", verdict.get("reason", ""))


def parse_verdict(raw: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of the judge's reply (tolerates code fences)."""
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if data.get("verdict") not in ("pass", "fail"):
        return None
    return data
# #endregion judge


def build_graders(specs: list[dict[str, Any]], judge_factory) -> list[Grader]:
    """Turn the YAML grader specs of one case into grader objects."""
    graders: list[Grader] = []
    for spec in specs:
        kind = spec["type"]
        if kind == "exact":
            graders.append(ExactMatch(spec["expected"]))
        elif kind == "numeric":
            graders.append(NumericTolerance(spec["expected"], spec.get("abs_tol", 1e-6), spec.get("rel_tol", 0.0)))
        elif kind == "contains":
            graders.append(Contains(spec.get("must"), spec.get("must_not")))
        elif kind == "tools":
            graders.append(
                ToolCalls(spec.get("required"), spec.get("forbidden"), spec.get("in_order", False), spec.get("max_steps"))
            )
        elif kind == "llm_judge":
            graders.append(LLMJudge(spec["rubric"], judge_factory(spec)))
        else:
            raise ValueError(f"unknown grader type {kind!r}")
    return graders
