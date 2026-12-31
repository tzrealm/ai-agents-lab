"""Eval runner: load cases, run n trials per case, grade, aggregate, gate."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import yaml

from agent import AgentResult, Model, extract_answer, run_agent
from graders import GradeResult, Grader, build_graders
from metrics import mean, pass_at_k, pass_hat_k, percentile
from tracer import Span, Tracer


@dataclass
class Pricing:
    """USD per million tokens. The defaults are illustrative, not real prices."""

    input_per_mtok: float = 1.0
    output_per_mtok: float = 5.0

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok) / 1_000_000


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases = yaml.safe_load(path.read_text(encoding="utf-8"))["cases"]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("case ids must be unique")
    return cases


# #region run
def grade_trial(graders: list[Grader], question: str, result: AgentResult) -> list[GradeResult]:
    """Grade one trial. Any error, in the agent or in a grader, is a failed grade."""
    if result.stop == "error":  # never let a lenient grader pass a broken run
        return [GradeResult("agent_error", False, result.final_text)]
    grades = []
    for g in graders:
        try:
            grades.append(g.grade(question, result))
        except Exception as exc:  # e.g. the judge API timed out
            grades.append(GradeResult(g.name, False, f"[error] {type(exc).__name__}: {exc}"))
    return grades


def usage_from_spans(spans: list[Span], pricing: Pricing) -> dict[str, Any]:
    """Derive steps, tokens, cost and latency from one trial's trace, so that a
    trial that crashed halfway still reports what it spent."""
    chats = [s for s in spans if s.attributes.get("gen_ai.operation.name") == "chat"]
    input_tokens = sum(s.attributes.get("gen_ai.usage.input_tokens", 0) for s in chats)
    output_tokens = sum(s.attributes.get("gen_ai.usage.output_tokens", 0) for s in chats)
    root = next((s for s in spans if s.name == "invoke_agent"), None)
    return {
        "steps": len(chats),
        "tools": [s.attributes["gen_ai.tool.name"] for s in spans if "gen_ai.tool.name" in s.attributes],
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": pricing.cost(input_tokens, output_tokens),
        "latency_s": root.duration_s if root else 0.0,
    }


def run_eval(
    cases: list[dict[str, Any]],
    model_factory: Callable[[int], Model],
    judge_factory: Callable[[dict], Any],
    tracer: Tracer,
    n_trials: int = 5,
    k: int = 3,
    pricing: Pricing | None = None,
) -> dict[str, Any]:
    """Run every case n_trials times. A trial passes iff all its graders pass."""
    if not 1 <= k <= n_trials:
        raise ValueError("need 1 <= k <= n_trials")
    pricing = pricing or Pricing()
    trials: list[dict[str, Any]] = []

    for case in cases:
        graders = build_graders(case["graders"], judge_factory)
        for t in range(n_trials):
            trace_id = f"{case['id']}#{t}"
            tracer.start_trace(trace_id)
            try:
                result = run_agent(case["question"], model_factory(t), tracer, case.get("max_steps", 8))
            except Exception as exc:  # an infrastructure error is a failed trial, not a crash
                result = AgentResult(final_text=f"[error] {type(exc).__name__}: {exc}", stop="error")
            grades = grade_trial(graders, case["question"], result)
            trials.append({
                "case_id": case["id"],
                "trial": t,
                "passed": all(g.passed for g in grades),
                "grades": [asdict(g) for g in grades],
                "answer": extract_answer(result.final_text),
                "stop": result.stop,
                **usage_from_spans(tracer.spans_for(trace_id), pricing),
            })
    return summarize(cases, trials, n_trials, k)
# #endregion run


# #region summarize
def summarize(cases: list[dict], trials: list[dict], n_trials: int, k: int) -> dict[str, Any]:
    per_case = []
    for case in cases:
        rows = [r for r in trials if r["case_id"] == case["id"]]
        c = sum(r["passed"] for r in rows)
        failures = Counter(g["grader"] for r in rows for g in r["grades"] if not g["passed"])
        per_case.append({
            "id": case["id"],
            "tags": case.get("tags", []),
            "n": n_trials,
            "c": c,
            "pass@1": pass_at_k(n_trials, c, 1),
            f"pass@{k}": pass_at_k(n_trials, c, k),
            f"pass^{k}": pass_hat_k(n_trials, c, k),
            "mean_steps": mean([r["steps"] for r in rows]),
            "mean_cost_usd": mean([r["cost_usd"] for r in rows]),
            "mean_latency_s": mean([r["latency_s"] for r in rows]),
            "failed_graders": dict(failures),
        })

    latencies = [r["latency_s"] for r in trials]
    regression = [p for p in per_case if "regression" in p["tags"]]
    overall = {
        "cases": len(per_case),
        "trials_per_case": n_trials,
        "k": k,
        "pass@1": mean([p["pass@1"] for p in per_case]),
        f"pass@{k}": mean([p[f"pass@{k}"] for p in per_case]),
        f"pass^{k}": mean([p[f"pass^{k}"] for p in per_case]),
        "regression_pass^k": mean([p[f"pass^{k}"] for p in regression]) if regression else None,
        "total_cost_usd": sum(r["cost_usd"] for r in trials),
        "total_tokens": sum(r["input_tokens"] + r["output_tokens"] for r in trials),
        "mean_steps": mean([r["steps"] for r in trials]),
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
    }
    return {"overall": overall, "cases": per_case, "trials": trials}
# #endregion summarize


# #region gate
def check_gate(report: dict[str, Any], threshold: float, metric: str = "pass@1") -> tuple[bool, str]:
    """Regression gate: fail if the chosen overall metric drops below threshold,
    or if any case tagged 'regression' is not fully reliable (pass^k < 1)."""
    overall = report["overall"]
    value = overall[metric]
    problems = []
    if value < threshold:
        problems.append(f"{metric} = {value:.3f} < threshold {threshold:.3f}")
    k = overall["k"]
    flaky_regressions = [p["id"] for p in report["cases"] if "regression" in p["tags"] and p[f"pass^{k}"] < 1.0]
    if flaky_regressions:
        problems.append(f"regression cases not passing reliably: {flaky_regressions}")
    if problems:
        return False, "GATE FAILED: " + "; ".join(problems)
    return True, f"GATE PASSED: {metric} = {value:.3f} >= {threshold:.3f}"
# #endregion gate


def format_table(report: dict[str, Any]) -> str:
    k = report["overall"]["k"]
    header = f"{'case':<24} {'c/n':>5} {'pass@1':>7} {f'pass@{k}':>7} {f'pass^{k}':>7} {'steps':>6} " \
             f"{'cost $':>9} {'lat s':>6}  failed graders"
    lines = [header, "-" * len(header)]
    for p in report["cases"]:
        failed = ", ".join(f"{g}x{n}" for g, n in p["failed_graders"].items())
        lines.append(
            f"{p['id']:<24} {p['c']:>2}/{p['n']:<2} {p['pass@1']:>7.2f} {p[f'pass@{k}']:>7.2f} "
            f"{p[f'pass^{k}']:>7.2f} {p['mean_steps']:>6.1f} {p['mean_cost_usd']:>9.5f} "
            f"{p['mean_latency_s']:>6.2f}  {failed}"
        )
    o = report["overall"]
    lines.append("-" * len(header))
    lines.append(
        f"{'OVERALL':<24} {'':>5} {o['pass@1']:>7.2f} {o[f'pass@{k}']:>7.2f} {o[f'pass^{k}']:>7.2f} "
        f"{o['mean_steps']:>6.1f} {o['total_cost_usd']:>9.5f} {o['latency_p50_s']:>6.2f}  "
        f"(cost = total, latency = p50; p95 = {o['latency_p95_s']:.2f}s)"
    )
    return "\n".join(lines)


def save_report(report: dict[str, Any], path: Path, config: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"config": config, **report}, indent=2), encoding="utf-8")
