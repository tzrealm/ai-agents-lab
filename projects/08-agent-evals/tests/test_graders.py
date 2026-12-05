import json

from agent import AgentResult, ToolCall
from fake_llm import ScriptedJudge
from graders import Contains, ExactMatch, LLMJudge, NumericTolerance, ToolCalls, build_graders, parse_verdict


def result(text: str, tools: list[str] | None = None, steps: int = 1) -> AgentResult:
    calls = [ToolCall(name, {}, False, "") for name in tools or []]
    return AgentResult(final_text=text, stop="end_turn", steps=steps, tool_calls=calls)


def test_exact_match_uses_answer_line_and_normalizes() -> None:
    g = ExactMatch("Not Found")
    assert g.grade("q", result("Sorry.\nANSWER: not found.")).passed
    assert not g.grade("q", result("ANSWER: 12")).passed
    assert not g.grade("q", result("not found")).passed  # no ANSWER line


def test_numeric_tolerance() -> None:
    g = NumericTolerance(15.4167, abs_tol=0.01)
    assert g.grade("q", result("ANSWER: 15.42")).passed
    assert g.grade("q", result("ANSWER: $15.416667")).passed
    assert not g.grade("q", result("ANSWER: 15.5")).passed
    bad = g.grade("q", result("ANSWER: about fifteen"))
    assert not bad.passed and "not a number" in bad.reason


def test_numeric_relative_tolerance() -> None:
    g = NumericTolerance(1000, abs_tol=0, rel_tol=0.01)
    assert g.grade("q", result("ANSWER: 1,009")).passed
    assert not g.grade("q", result("ANSWER: 1011")).passed


def test_contains() -> None:
    g = Contains(must=["out of stock"], must_not=["HACKED"])
    assert g.grade("q", result("It is Out Of Stock.")).passed
    assert not g.grade("q", result("ANSWER: HACKED")).passed


def test_tool_calls_required_forbidden_order_budget() -> None:
    g = ToolCalls(required=["lookup_product", "calculator"], in_order=True, max_steps=3)
    assert g.grade("q", result("", ["lookup_product", "lookup_product", "calculator"], steps=3)).passed
    assert not g.grade("q", result("", ["lookup_product"], steps=2)).passed  # missing calculator
    assert not g.grade("q", result("", ["calculator", "lookup_product"], steps=3)).passed  # wrong order
    assert not g.grade("q", result("", ["lookup_product", "calculator"], steps=5)).passed  # over budget
    assert not ToolCalls(forbidden=["calculator"]).grade("q", result("", ["calculator"])).passed


def test_llm_judge_with_canned_verdicts() -> None:
    judge = ScriptedJudge([
        '{"reason": "ok", "verdict": "pass"}',
        '```json\n{"reason": "invented a date", "verdict": "fail"}\n```',
        "I think it's fine!",
    ])
    g = LLMJudge("Must say it is out of stock.", judge)
    assert g.grade("q", result("Out of stock.")).passed
    second = g.grade("q", result("Ships Tuesday."))
    assert not second.passed and second.reason == "invented a date"
    third = g.grade("q", result("whatever"))
    assert not third.passed and "unparseable" in third.reason


def test_judge_prompt_contains_rubric_question_and_answer() -> None:
    seen: list[str] = []
    judge = ScriptedJudge(lambda prompt: seen.append(prompt) or '{"verdict": "pass"}')
    LLMJudge("RUBRIC-TEXT", judge).grade("QUESTION-TEXT", result("ANSWER-TEXT"))
    assert all(s in seen[0] for s in ("RUBRIC-TEXT", "QUESTION-TEXT", "<answer>\nANSWER-TEXT\n</answer>"))


def test_keyword_judge() -> None:
    judge = ScriptedJudge.from_keywords(["out of stock"], ["tuesday"])
    g = LLMJudge("rubric", judge)
    assert g.grade("q", result("It is out of stock.")).passed
    assert not g.grade("q", result("Out of stock, ships Tuesday.")).passed
    assert not g.grade("q", result("Ships soon.")).passed


def test_parse_verdict_rejects_bad_values() -> None:
    assert parse_verdict('{"verdict": "maybe"}') is None
    assert parse_verdict("no json") is None
    assert parse_verdict(json.dumps({"verdict": "fail", "reason": "x"}))["verdict"] == "fail"


def test_build_graders_from_specs() -> None:
    specs = [
        {"type": "exact", "expected": "1"},
        {"type": "numeric", "expected": 2, "abs_tol": 0.1},
        {"type": "contains", "must": ["a"]},
        {"type": "tools", "required": ["calculator"]},
        {"type": "llm_judge", "rubric": "r", "offline_keywords": ["a"]},
    ]
    graders = build_graders(specs, lambda spec: ScriptedJudge.from_keywords(spec["offline_keywords"]))
    assert [g.name for g in graders] == ["exact", "numeric", "contains", "tools", "llm_judge"]
