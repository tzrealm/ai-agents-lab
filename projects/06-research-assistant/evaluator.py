"""Evaluator-optimizer: a critic reviews the draft, the writer revises, up to N rounds."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from llm import LLM, ask
from prompts import EVALUATOR_SYSTEM, REVISER_SYSTEM, evaluator_prompt, reviser_prompt


@dataclass
class Critique:
    approved: bool
    issues: list[str]


@dataclass
class RefineResult:
    draft: str
    drafts: list[str] = field(default_factory=list)  # every version, first draft included
    critiques: list[Critique] = field(default_factory=list)
    stopped_because: str = ""  # approved | max_rounds | no_progress

    @property
    def approved(self) -> bool:
        return self.stopped_because == "approved"


def parse_critique(text: str) -> Critique:
    """Parse the evaluator's JSON; anything unparseable counts as 'not approved'."""
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start : end + 1])
        issues = [str(i) for i in data.get("issues", [])]
        return Critique(approved=bool(data.get("approved")) and not issues, issues=issues)
    except (ValueError, AttributeError):
        return Critique(approved=False, issues=["Evaluator output was not valid JSON."])


def evaluate(llm: LLM, question: str, draft: str, sources: list[str]) -> Critique:
    return parse_critique(ask(llm, EVALUATOR_SYSTEM, evaluator_prompt(question, draft, sources)))


# #region refine
def refine(
    llm: LLM,
    question: str,
    draft: str,
    sources: list[str],
    findings: str,
    max_rounds: int = 3,
) -> RefineResult:
    """Generator + critic loop with three stopping criteria."""
    result = RefineResult(draft=draft, drafts=[draft])
    for round_number in range(1, max_rounds + 1):
        critique = evaluate(llm, question, result.draft, sources)
        result.critiques.append(critique)
        if critique.approved:
            result.stopped_because = "approved"
            return result
        if round_number == max_rounds:
            break  # no point revising a draft nobody will review
        revised = ask(llm, REVISER_SYSTEM, reviser_prompt(question, result.draft, critique.issues, findings))
        if revised.strip() == result.draft.strip():
            result.stopped_because = "no_progress"
            return result
        result.draft = revised
        result.drafts.append(revised)
    result.stopped_because = "max_rounds"
    return result
# #endregion refine
