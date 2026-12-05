"""A permission gate: allow / ask / deny rules plus an injectable approver.

Rules look like ``tool(pattern)``, for example ``run_command(pytest*)`` or
``edit_file(tests/*)``. A bare ``tool`` matches every call to that tool.

Evaluation order is deny, then ask, then allow, and the first match in that
order wins, so a broad deny can never be undone by a narrower allow. A call
that matches no rule falls back to ``default`` (``ask`` unless configured).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Callable, Literal

Effect = Literal["allow", "ask", "deny"]

_RULE_RE = re.compile(r"^\s*([A-Za-z_][\w]*)\s*(?:\((.*)\))?\s*$")


@dataclass(frozen=True)
class Rule:
    tool: str
    pattern: str = "*"

    @classmethod
    def parse(cls, text: str) -> "Rule":
        match = _RULE_RE.match(text)
        if not match:
            raise ValueError(f"Bad rule: {text!r}")
        return cls(tool=match.group(1), pattern=match.group(2) or "*")

    def matches(self, tool: str, subject: str) -> bool:
        return self.tool == tool and fnmatchcase(subject, self.pattern)


@dataclass(frozen=True)
class PermissionRequest:
    tool: str
    subject: str  # the path for file tools, the command line for run_command
    tool_input: dict


@dataclass(frozen=True)
class Decision:
    allowed: bool
    effect: Effect  # which rule class decided (or "ask" when a human/callback decided)
    reason: str


# An approver answers "ask" decisions. Tests inject a fake; a CLI would prompt.
Approver = Callable[[PermissionRequest], bool]


# #region gate
class PermissionGate:
    def __init__(
        self,
        allow: list[str] = (),
        ask: list[str] = (),
        deny: list[str] = (),
        approver: Approver | None = None,
        default: Effect = "ask",
    ) -> None:
        self.rules: dict[Effect, list[Rule]] = {
            "deny": [Rule.parse(r) for r in deny],
            "ask": [Rule.parse(r) for r in ask],
            "allow": [Rule.parse(r) for r in allow],
        }
        self.approver = approver
        self.default = default

    def evaluate(self, tool: str, subject: str) -> tuple[Effect, str]:
        """Return the effect that applies and a human-readable reason."""
        for effect in ("deny", "ask", "allow"):  # fixed precedence, not specificity
            for rule in self.rules[effect]:
                if rule.matches(tool, subject):
                    return effect, f"matched {effect} rule {rule.tool}({rule.pattern})"
        return self.default, f"no rule matched; default is {self.default}"

    def check(self, request: PermissionRequest) -> Decision:
        effect, reason = self.evaluate(request.tool, request.subject)
        if effect == "allow":
            return Decision(True, "allow", reason)
        if effect == "deny":
            return Decision(False, "deny", reason)
        # effect == "ask": no approver means nobody can say yes, so fail closed
        if self.approver is None:
            return Decision(False, "ask", reason + "; no approver available")
        approved = self.approver(request)
        verdict = "approved" if approved else "rejected"
        return Decision(approved, "ask", f"{reason}; {verdict} by approver")
# #endregion gate
