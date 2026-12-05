from evaluator import parse_critique, refine
from fake_llm import FakeResearchLLM

DRAFT = "# Brief\n\n## Costs\n- Subagents cost tokens. [token-costs]"


def test_parse_critique() -> None:
    assert parse_critique('{"approved": true, "issues": []}').approved
    assert not parse_critique('Sure! {"approved": true, "issues": ["x"]}').approved
    bad = parse_critique("looks fine to me")
    assert not bad.approved and bad.issues


def test_revision_loop_stops_when_approved() -> None:
    llm = FakeResearchLLM()
    result = refine(llm, "Q?", DRAFT, ["token-costs"], "<findings/>", max_rounds=3)
    assert result.stopped_because == "approved"
    assert len(result.critiques) == 2 and len(result.drafts) == 2
    assert "## Recommendation" in result.draft


def test_round_cap_with_strict_evaluator() -> None:
    llm = FakeResearchLLM(strict_evaluator=True)
    result = refine(llm, "Q?", DRAFT, ["token-costs"], "<findings/>", max_rounds=3)
    assert result.stopped_because == "max_rounds"
    assert len(result.critiques) == 3  # three reviews ...
    assert len(llm.calls_for("reviser")) == 2  # ... but no revision after the last one


def test_uncited_bullets_are_flagged() -> None:
    llm = FakeResearchLLM()
    result = refine(llm, "Q?", DRAFT + "\n- An unsupported claim.", ["token-costs"], "", max_rounds=1)
    assert result.stopped_because == "max_rounds"
    assert any("Uncited" in issue for issue in result.critiques[0].issues)
