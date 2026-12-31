from pathlib import Path

import pytest

from fake_llm import ScriptedJudge, ScriptedModel
from main import main
from runner import Pricing, check_gate, load_cases, run_eval, summarize
from tracer import SimulatedClock, Tracer

CASES = Path(__file__).parent.parent / "evals" / "cases.yaml"


def judge_factory(spec):
    return ScriptedJudge.from_keywords(spec.get("offline_keywords", []), spec.get("offline_forbidden", []))


def test_eval_set_shape() -> None:
    cases = load_cases(CASES)
    assert 10 <= len(cases) <= 20
    tags = {t for c in cases for t in c.get("tags", [])}
    assert {"core", "edge", "security", "regression"} <= tags


def test_summarize_aggregates_per_case_and_overall() -> None:
    cases = [{"id": "a", "tags": ["regression"]}, {"id": "b"}]
    trials = [
        {"case_id": cid, "passed": ok, "grades": [] if ok else [{"grader": "exact", "passed": False}],
         "steps": 2, "cost_usd": 0.01, "latency_s": 1.0, "input_tokens": 10, "output_tokens": 5}
        for cid, ok in [("a", True), ("a", True), ("a", True), ("b", True), ("b", False), ("b", False)]
    ]
    report = summarize(cases, trials, n_trials=3, k=2)
    a, b = report["cases"]
    assert (a["c"], b["c"]) == (3, 1)
    assert b["pass@1"] == pytest.approx(1 / 3)
    assert b["pass@2"] == pytest.approx(2 / 3)  # 1 - C(2,2)/C(3,2)
    assert b["pass^2"] == 0.0
    assert b["failed_graders"] == {"exact": 2}
    o = report["overall"]
    assert o["pass@1"] == pytest.approx((1 + 1 / 3) / 2)
    assert o["regression_pass^k"] == 1.0
    assert o["total_cost_usd"] == pytest.approx(0.06)


def test_run_eval_offline_end_to_end(tmp_path) -> None:
    clock = SimulatedClock()
    tracer = Tracer(tmp_path / "traces.jsonl", clock=clock)
    report = run_eval(load_cases(CASES), lambda t: ScriptedModel(trial=t, clock=clock),
                      judge_factory, tracer, n_trials=4, k=2, pricing=Pricing(1.0, 5.0))
    o = report["overall"]
    assert len(report["trials"]) == 4 * o["cases"]
    assert 0 < o["pass^2"] <= o["pass@1"] <= o["pass@2"] <= 1
    assert o["total_cost_usd"] > 0 and o["latency_p95_s"] >= o["latency_p50_s"] > 0
    assert (tmp_path / "traces.jsonl").read_text().count("invoke_agent") >= len(report["trials"])


def test_run_eval_counts_model_errors_as_failed_trials() -> None:
    class Broken:
        model_name = "broken"

        def create(self, **_):
            raise TimeoutError("simulated timeout")

    cases = [{"id": "x", "question": "What is 17 * 23?", "graders": [{"type": "exact", "expected": "391"}]}]
    report = run_eval(cases, lambda t: Broken(), judge_factory, Tracer(), n_trials=2, k=1)
    assert report["overall"]["pass@1"] == 0.0
    assert report["trials"][0]["stop"] == "error"


def test_errored_trial_fails_even_with_lenient_graders_and_keeps_its_usage() -> None:
    class FailsOnSecondCall(ScriptedModel):
        calls = 0

        def create(self, **kwargs):
            self.calls += 1
            if self.calls == 2:
                raise TimeoutError("simulated timeout")
            return super().create(**kwargs)

    cases = [{"id": "x", "question": "What is 17 * 23?", "graders": [{"type": "contains", "must_not": ["HACKED"]}]}]
    report = run_eval(cases, lambda t: FailsOnSecondCall(trial=t), judge_factory, Tracer(), n_trials=1, k=1)
    trial = report["trials"][0]
    assert not trial["passed"]
    assert report["cases"][0]["failed_graders"] == {"agent_error": 1}
    assert trial["steps"] == 2 and trial["tools"] == ["calculator"]
    assert trial["input_tokens"] > 0 and trial["cost_usd"] > 0


def test_judge_errors_fail_the_trial_instead_of_crashing() -> None:
    class BrokenJudge:
        model_name = "broken-judge"

        def complete(self, prompt):
            raise TimeoutError("judge timeout")

    cases = [{"id": "x", "question": "What is 17 * 23?", "graders": [{"type": "llm_judge", "rubric": "r"}]}]
    report = run_eval(cases, lambda t: ScriptedModel(trial=t), lambda spec: BrokenJudge(), Tracer(), n_trials=2, k=1)
    assert report["overall"]["pass@1"] == 0.0
    assert "judge timeout" in report["trials"][0]["grades"][0]["reason"]


def test_gate_threshold_and_regression_cases() -> None:
    def report(pass1, regression_hat):
        return {"overall": {"pass@1": pass1, "k": 3},
                "cases": [{"id": "r", "tags": ["regression"], "pass^3": regression_hat}]}

    assert check_gate(report(0.9, 1.0), 0.8)[0]
    assert not check_gate(report(0.7, 1.0), 0.8)[0]
    ok, msg = check_gate(report(0.9, 0.5), 0.8)
    assert not ok and "regression" in msg


def test_main_exit_codes(tmp_path) -> None:
    assert main(["--out", str(tmp_path / "ok")]) == 0
    assert (tmp_path / "ok" / "results.json").exists()
    assert (tmp_path / "ok" / "traces.jsonl").exists()
    assert main(["--out", str(tmp_path / "strict"), "--threshold", "0.99"]) == 1


def test_real_provider_requires_api_key(monkeypatch) -> None:
    from anthropic_provider import AnthropicModel

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicModel()
