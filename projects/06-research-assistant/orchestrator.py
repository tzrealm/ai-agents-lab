"""Orchestrator-workers: plan subtasks, run subagents in parallel, merge, review, approve."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from approval import ApprovalDecision, ApprovalHook, ApprovalRequest
from evaluator import RefineResult, refine
from llm import LLM, LLMError, ask
from prompts import PLANNER_SYSTEM, WRITER_SYSTEM, findings_block, planner_prompt, writer_prompt
from search import SearchIndex
from worker import Subtask, WorkerResult, run_worker


@dataclass
class ResearchConfig:
    max_subtasks: int = 4
    max_workers: int = 4  # threads running subagents at the same time
    max_rounds: int = 3  # evaluator rounds
    worker_max_turns: int = 6
    max_searches: int = 3  # per worker


@dataclass
class ResearchReport:
    question: str
    subtasks: list[Subtask] = field(default_factory=list)
    worker_results: list[WorkerResult] = field(default_factory=list)
    refinement: RefineResult | None = None
    decision: ApprovalDecision | None = None
    final: str | None = None  # set only after human approval
    status: str = "pending"  # approved | rejected | failed


def parse_plan(text: str, max_subtasks: int) -> list[Subtask]:
    """Parse the planner's JSON list of subtasks."""
    start, end = text.find("["), text.rfind("]")
    try:
        items = json.loads(text[start : end + 1])
    except ValueError as exc:
        raise LLMError(f"Planner returned invalid JSON: {exc}") from exc
    subtasks = []
    for n, item in enumerate(items[:max_subtasks], start=1):
        subtasks.append(
            Subtask(
                id=str(item.get("id") or f"s{n}"),
                title=str(item.get("title", f"Subtask {n}")),
                objective=str(item.get("objective", "")),
                query=str(item.get("query") or item.get("objective", "")),
            )
        )
    if not subtasks:
        raise LLMError("Planner returned no subtasks.")
    return subtasks


def plan_subtasks(llm: LLM, question: str, max_subtasks: int) -> list[Subtask]:
    return parse_plan(ask(llm, PLANNER_SYSTEM, planner_prompt(question, max_subtasks)), max_subtasks)


# #region dispatch
def dispatch(
    subtasks: list[Subtask],
    run_one: Callable[[Subtask], WorkerResult],
    max_workers: int,
) -> list[WorkerResult]:
    """Run subagents concurrently; return results in plan order. One failure doesn't sink the rest."""

    def safe_run(subtask: Subtask) -> WorkerResult:
        try:
            return run_one(subtask)
        except Exception as exc:  # a crashed worker becomes a failed result
            return WorkerResult(subtask=subtask, notes="", stop="error", error=repr(exc))

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(safe_run, subtasks))
# #endregion dispatch


def merge_findings(results: list[WorkerResult]) -> str:
    """Condensed worker notes, as the lead sees them. Raw search results never get here."""
    return findings_block([(r.subtask.id, r.subtask.title, r.notes) for r in results if r.ok])


# #region research
def run_research(
    question: str,
    lead_llm: LLM,
    worker_llm: LLM,
    index: SearchIndex,
    approval_hook: ApprovalHook,
    config: ResearchConfig | None = None,
) -> ResearchReport:
    config = config or ResearchConfig()
    report = ResearchReport(question=question)

    # 1. Plan: the orchestrator decides the subtasks for THIS question.
    report.subtasks = plan_subtasks(lead_llm, question, config.max_subtasks)

    # 2. Dispatch: one isolated subagent per subtask, in parallel.
    report.worker_results = dispatch(
        report.subtasks,
        lambda st: run_worker(worker_llm, index, st, config.worker_max_turns, config.max_searches),
        config.max_workers,
    )
    succeeded = [r for r in report.worker_results if r.ok]
    if not succeeded:
        report.status = "failed"
        return report

    # 3. Merge: the writer synthesizes condensed notes into one draft.
    findings = merge_findings(succeeded)
    sources = sorted({doc for r in succeeded for doc in r.sources})
    draft = ask(lead_llm, WRITER_SYSTEM, writer_prompt(question, findings))

    # 4. Evaluator-optimizer loop with a round cap.
    report.refinement = refine(lead_llm, question, draft, sources, findings, config.max_rounds)

    # 5. Human approval before anything is "published".
    last = report.refinement.critiques[-1]
    report.decision = approval_hook(
        ApprovalRequest(
            question=question,
            draft=report.refinement.draft,
            sources=sources,
            rounds=len(report.refinement.critiques),
            evaluator_approved=report.refinement.approved,
            open_issues=[] if last.approved else last.issues,
        )
    )
    if report.decision.approved:
        report.final = report.refinement.draft
        report.status = "approved"
    else:
        report.status = "rejected"
    return report
# #endregion research
