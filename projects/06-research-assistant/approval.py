"""Human-in-the-loop approval hook, called once before the report is finalized."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ApprovalRequest:
    question: str
    draft: str
    sources: list[str]
    rounds: int
    evaluator_approved: bool
    open_issues: list[str] = field(default_factory=list)


@dataclass
class ApprovalDecision:
    approved: bool
    feedback: str = ""


ApprovalHook = Callable[[ApprovalRequest], ApprovalDecision]


def auto_approve(request: ApprovalRequest) -> ApprovalDecision:
    return ApprovalDecision(approved=True, feedback="auto-approved")


def auto_deny(request: ApprovalRequest) -> ApprovalDecision:
    return ApprovalDecision(approved=False, feedback="auto-denied")


# #region console
def console_approval(
    request: ApprovalRequest,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> ApprovalDecision:
    """Show a concise review summary and ask a person to approve or reject."""
    status = "approved by evaluator" if request.evaluator_approved else "evaluator NOT satisfied"
    print_fn("\n=== Review before publishing ===")
    print_fn(f"Question: {request.question}")
    print_fn(f"Evaluator rounds: {request.rounds} ({status})")
    for issue in request.open_issues:
        print_fn(f"  open issue: {issue}")
    print_fn(f"Sources: {', '.join(request.sources) or 'none'}")
    print_fn("--- draft ---\n" + request.draft + "\n-------------")
    answer = input_fn("Publish this report? [y/N] ").strip().lower()
    if answer in {"y", "yes"}:
        return ApprovalDecision(approved=True)
    return ApprovalDecision(approved=False, feedback=input_fn("Why not? ").strip())
# #endregion console
