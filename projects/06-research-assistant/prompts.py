"""System prompts and prompt builders for every role.

The fake LLM recognizes a role by its system prompt, so keep these as constants.
"""

PLANNER_SYSTEM = """You are the research planner (orchestrator).
Break the user's question into independent research subtasks that together cover it.
Reply with JSON only: a list of objects with keys "id", "title", "objective", "query".
Use short ids like "s1", "s2". Do not overlap subtasks."""

WORKER_SYSTEM = """You are a research worker (subagent).
You receive ONE subtask. Use the search_corpus tool to find evidence, then reply with
concise bullet-point notes. End every bullet with the source id in brackets, e.g. [doc-id].
Only use facts from search results. Stay inside your subtask's boundaries."""

WRITER_SYSTEM = """You are the research writer.
Merge the workers' findings into one Markdown answer with a section per finding.
Keep every citation in [doc-id] form. Do not add facts that are not in the findings."""

EVALUATOR_SYSTEM = """You are a strict research reviewer.
Check the draft against these criteria:
1. It contains a "## Recommendation" section that answers the question directly.
2. Every bullet point ends with at least one [doc-id] citation.
3. It only cites ids listed in <sources>.
Reply with JSON only: {"approved": true|false, "issues": ["..."]}."""

REVISER_SYSTEM = """You are the research writer revising a draft.
Fix every issue the reviewer listed, using only the findings provided.
Return the full revised Markdown draft and nothing else."""


def planner_prompt(question: str, max_subtasks: int) -> str:
    return (
        f"<question>{question}</question>\n"
        f"Return between 2 and {max_subtasks} subtasks as JSON."
    )


# #region worker_prompt
def worker_prompt(subtask_id: str, title: str, objective: str, query: str, max_searches: int) -> str:
    """A complete, self-contained task description: the worker sees nothing else."""
    return (
        f"<subtask id=\"{subtask_id}\" title=\"{title}\">\n"
        f"<objective>{objective}</objective>\n"
        f"<suggested_query>{query}</suggested_query>\n"
        "<output_format>3-6 bullet points, each ending with [doc-id].</output_format>\n"
        f"<boundaries>Use at most {max_searches} searches. Other workers cover other "
        "angles of the question, so stay within this objective.</boundaries>\n"
        "</subtask>"
    )
# #endregion worker_prompt


def findings_block(findings: list[tuple[str, str, str]]) -> str:
    """findings: (subtask_id, title, notes) triples."""
    parts = [f'<finding id="{sid}" title="{title}">\n{notes}\n</finding>' for sid, title, notes in findings]
    return "<findings>\n" + "\n".join(parts) + "\n</findings>"


def writer_prompt(question: str, findings: str) -> str:
    return f"<question>{question}</question>\n{findings}"


def evaluator_prompt(question: str, draft: str, sources: list[str]) -> str:
    return (
        f"<question>{question}</question>\n<draft>\n{draft}\n</draft>\n"
        f"<sources>{', '.join(sources)}</sources>"
    )


def reviser_prompt(question: str, draft: str, issues: list[str], findings: str) -> str:
    issue_lines = "\n".join(f"- {issue}" for issue in issues)
    return (
        f"<question>{question}</question>\n<draft>\n{draft}\n</draft>\n"
        f"<issues>\n{issue_lines}\n</issues>\n{findings}"
    )
