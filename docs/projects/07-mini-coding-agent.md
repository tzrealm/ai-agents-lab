# Project: 07-mini-coding-agent

> **What you'll build**: a minimal coding-agent harness in plain Python. File and shell tools confined to a workspace, a permission gate with allow / ask / deny rules, an append-only JSONL session log with resume, simple context compaction, and step and time budgets. A scripted fake model drives it to fix a real bug in a tiny repo, so everything runs offline.

- **Code**: [`projects/07-mini-coding-agent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/07-mini-coding-agent)
- **Read first**: [What Is a Harness](/agents/what-is-a-harness), [Permissions, Approvals, and Sandboxing](/agents/permissions-sandboxing), [Session Logs, Resume, and Interrupts](/agents/sessions-interrupts)
- **Case studies this imitates**: [Inside Claude Code](/agents/inside-claude-code), [Inside OpenAI Codex CLI](/agents/inside-codex-cli)

## How to run

```bash
cd projects/07-mini-coding-agent
uv sync
uv run python main.py    # offline demo, scripted fake model
uv run pytest            # offline tests, no API key
```

To try a real model: `AGENT_PROVIDER=anthropic` with `ANTHROPIC_API_KEY` set (optional `AGENT_MODEL`, default `claude-opus-5-5`). Only do this on throwaway code.

No API key? See [Running Projects with a Local Model (Ollama)](/projects/local-models).

## Architecture

```mermaid
flowchart TB
    D["demo.py<br/>temp copy of repo"] --> A["agent.py loop"]
    A --> LLM["llm.py<br/>fake or Anthropic"]
    A --> G["permissions.py"]
    G --> T["tools.py"]
    T --> W["workspace.py<br/>confined tools"]
    A --> S[("session.py<br/>JSONL log")]
    A --> C["compaction.py"]
    S --> C
```

| File | Harness part |
|---|---|
| `workspace.py` | Tool runtime + in-process confinement |
| `tools.py` | Tool schemas and dispatcher (capability) |
| `permissions.py` | Permission gate (permission) |
| `session.py` | Session log, rebuild, crash repair |
| `compaction.py` | Context manager |
| `agent.py` | Agent loop, budgets, interjections, cancellation |
| `llm.py` | Provider adapters |
| `demo.py` | The scripted task and configuration |

## The demo task

`sample_repo/stats.py` has a bug: `mean()` divides by `len(values) - 1`. Two of three tests in `sample_repo/test_stats.py` fail. The demo copies the folder to a temporary directory (the committed files are never touched), then runs in two phases:

1. A fresh agent with a budget of **3 model calls** lists files, reads `stats.py`, runs the tests, and stops with status `max_steps`.
2. A **new** `Agent` object resumes from `session.jsonl`, edits the bug (the approver is asked because `edit_file` is an "ask" rule), reruns the tests, and finishes.

Expected output (paths differ):

```text
Phase 1: start with a tight budget of 3 model calls
  model: Let me look at the repository.
  tool: list_files(.) -> ok: README.md
  tool: read_file(stats.py) -> ok: """A tiny module with a bug for the agent to fix."""
  model: Run the tests first to see the failure.
  tool: run_command(pytest -q) -> ok: exit code 1
  run_end: max_steps after 3 model calls

Phase 2: a fresh Agent object resumes from the JSONL log
  resume: rebuilt 7 messages from 12 events
  model: mean() divides by len - 1; it should divide by len.
  [approver] auto-approving edit_file(stats.py)
  tool: edit_file(stats.py) -> ok: Edited stats.py.
  tool: run_command(pytest -q) -> ok: exit code 0
  model: Fixed: mean() now divides by len(values). All tests pass.
  run_end: completed after 3 model calls
```

The fake model is a small policy that looks at the last tool call and its result, so it keeps working after a resume or a compaction:

<<< @/../projects/07-mini-coding-agent/demo.py#policy

## Walkthrough

### 1. Confinement: resolve, then check

Every model-supplied path is resolved (collapsing `..` and following symlinks) and must stay inside the workspace root. Checking the resolved path, not the string, is what blocks symlink escapes.

<<< @/../projects/07-mini-coding-agent/workspace.py#confinement

Edits use exact, unique string replacement, the same contract as Claude Code's `Edit` tool:

<<< @/../projects/07-mini-coding-agent/workspace.py#edit

### 2. Commands: allowlist, no shell, timeout

The model picks a command *name*; the harness decides what it runs. There's no shell, so `&&`, `|`, and `>` are inert arguments.

<<< @/../projects/07-mini-coding-agent/workspace.py#run_command

### 3. The permission gate

Deny → ask → allow, first match wins; anything unmatched asks; "ask" without an approver fails closed.

<<< @/../projects/07-mini-coding-agent/permissions.py#gate

<<< @/../projects/07-mini-coding-agent/demo.py#gate_config

### 4. The loop

Budgets are checked at the top of every iteration, interjections are delivered before each model call, and all tool results for a turn go into one user message.

<<< @/../projects/07-mini-coding-agent/agent.py#loop

Each tool call passes through the gate, and the decision is logged next to it:

<<< @/../projects/07-mini-coding-agent/agent.py#run_tool

### 5. The session log and resume

<<< @/../projects/07-mini-coding-agent/session.py#log

<<< @/../projects/07-mini-coding-agent/session.py#rebuild

<<< @/../projects/07-mini-coding-agent/agent.py#resume

### 6. Compaction

When the JSON size of the messages passes `max_context_chars`, the agent keeps the task, adds a summary, and keeps the recent tail starting at an assistant message, so no `tool_result` loses its `tool_use`. The compaction is logged as an event and replayed by the same function:

<<< @/../projects/07-mini-coding-agent/compaction.py#apply

### 7. Optional real model

<<< @/../projects/07-mini-coding-agent/llm.py#anthropic

## What the tests cover

| Test file | Checks |
|---|---|
| `test_workspace.py` | `..`, absolute paths, and symlink escapes rejected; unique-match edits; allowlist; argument checks; shell syntax inert; timeout |
| `test_permissions.py` | Rule parsing; deny beats a more specific allow; ask beats allow and calls the approver; fail closed without an approver |
| `test_session.py` | Append-only writes across reopen; torn last line; dangling tool-use repair; interjection and compaction replay; log replays to the exact final context; cancel closes every tool call |
| `test_end_to_end.py` | Demo fixes the bug in a temp copy and leaves `sample_repo/` untouched; gate blocks editing tests; resume after a simulated crash mid-tool-call |

`pyproject.toml` sets `testpaths = ["tests"]` so the deliberately failing `sample_repo/test_stats.py` is never collected by the project's own test run.

## Exercises

1. Remove `edit_file(test_*)` from the deny list and write a fake model that "fixes" the bug by editing the test. Which test catches it?
2. Set `max_context_chars=1500` in `run_demo` and read the `compaction` event in the log. Does the fake model still finish? Why?
3. Replace `auto_approver` with one that calls `input()`, then deny the edit. What does the model see?
4. Add a `--fork` option: copy the first N events of a log into a new file and resume from there.
5. Run `run_command` inside a container (`docker run --rm -v <workspace>:/w -w /w python:3.12 …`) while keeping file tools on the host. What changes in the threat model?

## Safety notes

The confinement and allowlist run in the agent's own process and stop mistakes, not attackers. `pytest` executes the workspace's code, so a malicious repo can run anything through it. See the [project README](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/07-mini-coding-agent#safety-notes) and [Permissions, Approvals, and Sandboxing](/agents/permissions-sandboxing).
