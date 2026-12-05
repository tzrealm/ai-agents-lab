import threading

from approval import ApprovalDecision, ApprovalRequest, auto_approve, auto_deny, console_approval
from fake_llm import FakeResearchLLM
from orchestrator import ResearchConfig, dispatch, parse_plan, run_research
from search import SearchIndex
from worker import Subtask, WorkerResult

INDEX = SearchIndex.from_dir()
QUESTION = "When should a research assistant use parallel subagents?"


def test_parse_plan_caps_and_fills_defaults() -> None:
    plan = parse_plan('Plan: [{"title": "A", "objective": "o1"}, {"id": "x", "query": "q"}, {}]', max_subtasks=2)
    assert [s.id for s in plan] == ["s1", "x"]
    assert plan[0].query == "o1"


def test_dispatch_runs_workers_in_parallel() -> None:
    subtasks = [Subtask(f"s{i}", "t", "o", "q") for i in range(3)]
    barrier = threading.Barrier(3, timeout=5)  # only passes if all 3 run at once

    def run_one(st: Subtask) -> WorkerResult:
        barrier.wait()
        return WorkerResult(subtask=st, notes=f"- notes for {st.id} [x]")

    results = dispatch(subtasks, run_one, max_workers=3)
    assert [r.subtask.id for r in results] == ["s0", "s1", "s2"]  # plan order kept
    assert all(r.ok for r in results)


def test_dispatch_isolates_failures() -> None:
    def run_one(st: Subtask) -> WorkerResult:
        if st.id == "bad":
            raise RuntimeError("boom")
        return WorkerResult(subtask=st, notes="- fine [x]")

    results = dispatch([Subtask("bad", "t", "o", "q"), Subtask("good", "t", "o", "q")], run_one, 2)
    assert not results[0].ok and "boom" in results[0].error
    assert results[1].ok


def test_each_worker_gets_isolated_context() -> None:
    llm = FakeResearchLLM()
    report = run_research(QUESTION, llm, llm, INDEX, auto_approve)
    transcripts = [r.messages for r in report.worker_results]
    assert len({id(t) for t in transcripts}) == len(transcripts)  # separate lists
    for result in report.worker_results:
        first = result.messages[0]["content"]
        assert f'id="{result.subtask.id}"' in first
        for other in report.subtasks:
            if other.id != result.subtask.id:
                assert other.query not in first  # never sees sibling subtasks
    # The lead never sees raw search results, only condensed notes.
    for call in llm.calls_for("writer"):
        assert "tool_result" not in str(call.messages)


def test_full_run_approved() -> None:
    llm = FakeResearchLLM()
    report = run_research(QUESTION, llm, llm, INDEX, auto_approve)
    assert report.status == "approved"
    assert len(report.subtasks) == 3 and all(r.ok for r in report.worker_results)
    assert report.refinement.stopped_because == "approved"
    assert "## Recommendation" in report.final


def test_full_run_denied_by_human() -> None:
    llm = FakeResearchLLM()
    report = run_research(QUESTION, llm, llm, INDEX, auto_deny)
    assert report.status == "rejected" and report.final is None
    assert report.refinement.draft  # the draft is kept for the next attempt


def test_approval_request_reports_open_issues_after_round_cap() -> None:
    seen: list[ApprovalRequest] = []

    def hook(request: ApprovalRequest) -> ApprovalDecision:
        seen.append(request)
        return ApprovalDecision(approved=False, feedback="evaluator not satisfied")

    llm = FakeResearchLLM(strict_evaluator=True)
    report = run_research(QUESTION, llm, llm, INDEX, hook, ResearchConfig(max_rounds=2))
    assert len(seen) == 1
    assert seen[0].rounds == 2 and not seen[0].evaluator_approved and seen[0].open_issues
    assert report.decision.feedback == "evaluator not satisfied"


def test_console_approval() -> None:
    request = ApprovalRequest("Q?", "draft", ["a"], 1, True)
    yes = console_approval(request, input_fn=lambda _: "y", print_fn=lambda _: None)
    assert yes.approved
    answers = iter(["n", "needs more sources"])
    no = console_approval(request, input_fn=lambda _: next(answers), print_fn=lambda _: None)
    assert not no.approved and no.feedback == "needs more sources"


def test_main_runs_offline() -> None:
    from main import main

    report = main(["--yes"])
    assert report.status == "approved"
