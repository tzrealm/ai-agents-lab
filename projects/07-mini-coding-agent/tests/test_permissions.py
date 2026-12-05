import pytest

from permissions import PermissionGate, PermissionRequest, Rule


def req(tool: str, subject: str) -> PermissionRequest:
    return PermissionRequest(tool, subject, {})


def test_rule_parsing() -> None:
    assert Rule.parse("read_file") == Rule("read_file", "*")
    assert Rule.parse("run_command(pytest *)") == Rule("run_command", "pytest *")
    with pytest.raises(ValueError):
        Rule.parse("not a rule(")


def test_allow_and_deny() -> None:
    gate = PermissionGate(allow=["read_file"], deny=["read_file(.env*)"])
    assert gate.check(req("read_file", "stats.py")).allowed
    decision = gate.check(req("read_file", ".env"))
    assert not decision.allowed and decision.effect == "deny"


def test_deny_beats_more_specific_allow() -> None:
    gate = PermissionGate(allow=["run_command(git status*)"], deny=["run_command(git *)"])
    assert not gate.check(req("run_command", "git status")).allowed


def test_ask_beats_allow_and_uses_approver() -> None:
    seen = []

    def approver(request: PermissionRequest) -> bool:
        seen.append(request.subject)
        return request.subject == "stats.py"

    gate = PermissionGate(allow=["edit_file"], ask=["edit_file(*.py)"], approver=approver)
    assert gate.check(req("edit_file", "stats.py")).allowed
    assert not gate.check(req("edit_file", "other.py")).allowed
    assert gate.check(req("edit_file", "notes.txt")).allowed  # allow rule, no prompt
    assert seen == ["stats.py", "other.py"]


def test_unmatched_defaults_to_ask_and_fails_closed_without_approver() -> None:
    gate = PermissionGate(allow=["read_file"])
    decision = gate.check(req("write_file", "x.txt"))
    assert not decision.allowed
    assert decision.effect == "ask" and "no approver" in decision.reason
