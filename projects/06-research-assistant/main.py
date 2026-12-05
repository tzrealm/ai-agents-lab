"""Run the research assistant.

Offline by default (deterministic fake LLM). Use `--provider anthropic` with
ANTHROPIC_API_KEY set to call real models (AGENT_MODEL / WORKER_MODEL).
"""

from __future__ import annotations

import argparse
import os
import sys

from approval import auto_approve, console_approval
from fake_llm import FakeResearchLLM
from llm import anthropic_providers
from orchestrator import ResearchConfig, ResearchReport, run_research
from search import SearchIndex

DEFAULT_QUESTION = "When should a research assistant use parallel subagents?"


def print_report(report: ResearchReport) -> None:
    print(f"Question: {report.question}\n")
    print("Plan:")
    for st in report.subtasks:
        print(f"  [{st.id}] {st.title}: {st.objective}")
    print("\nWorkers (each with its own isolated context):")
    for r in report.worker_results:
        state = "ok" if r.ok else f"FAILED ({r.error})"
        print(f"  [{r.subtask.id}] {state}: {r.searches} search(es), "
              f"{len(r.messages)} messages, sources={r.sources}")
    if report.refinement:
        print("\nEvaluator rounds:")
        for n, critique in enumerate(report.refinement.critiques, start=1):
            verdict = "approved" if critique.approved else f"{len(critique.issues)} issue(s)"
            print(f"  round {n}: {verdict}")
            for issue in critique.issues:
                print(f"    - {issue}")
        print(f"  stopped because: {report.refinement.stopped_because}")
    if report.decision:
        print(f"\nHuman decision: {'approved' if report.decision.approved else 'rejected'}"
              + (f" ({report.decision.feedback})" if report.decision.feedback else ""))
    print(f"Status: {report.status}")
    if report.final:
        print("\n" + report.final)


def main(argv: list[str] | None = None) -> ResearchReport:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    parser.add_argument("--provider", choices=["fake", "anthropic"],
                        default=os.environ.get("AGENT_PROVIDER", "fake"))
    parser.add_argument("--yes", action="store_true", help="auto-approve the final report")
    parser.add_argument("--strict", action="store_true", help="fake evaluator never approves (shows the round cap)")
    parser.add_argument("--max-rounds", type=int, default=3)
    args = parser.parse_args(argv)

    if args.provider == "anthropic":
        lead_llm, worker_llm = anthropic_providers()
    else:
        lead_llm = worker_llm = FakeResearchLLM(strict_evaluator=args.strict)

    # Ask a person only when someone is at the terminal.
    hook = auto_approve if args.yes or not sys.stdin.isatty() else console_approval
    report = run_research(
        args.question,
        lead_llm,
        worker_llm,
        SearchIndex.from_dir(),
        hook,
        ResearchConfig(max_rounds=args.max_rounds),
    )
    print_report(report)
    return report


if __name__ == "__main__":
    main()
