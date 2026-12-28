# 07 · Mini Coding Agent

> A minimal coding agent harness: workspace-confined file and shell tools, an allow / ask / deny permission gate, an append-only JSONL session log with resume, simple context compaction, and step and time budgets. It fixes a bug in a tiny sample repo.

- **Related articles**:
  - [What Is a Harness](../../docs/agents/what-is-a-harness.md) · [中文](../../docs/zh/agents/what-is-a-harness.md)
  - [Permissions, Approvals, and Sandboxing](../../docs/agents/permissions-sandboxing.md) · [中文](../../docs/zh/agents/permissions-sandboxing.md)
  - [Session Logs, Resume, and Interrupts](../../docs/agents/sessions-interrupts.md) · [中文](../../docs/zh/agents/sessions-interrupts.md)
  - Companion walkthrough: [docs/projects/07-mini-coding-agent.md](../../docs/projects/07-mini-coding-agent.md) · [中文](../../docs/zh/projects/07-mini-coding-agent.md)
- **Prerequisites**: the agent loop and tool calling (stages 2–3), basic Python and pytest
- **Learning goals**:
  - [ ] Separate *capability* (what a tool can do) from *permission* (whether this call may run)
  - [ ] Confine file tools to a workspace and see how path traversal and symlink escapes are blocked
  - [ ] Run commands without a shell, from an allowlist, with a timeout
  - [ ] Treat the session log as the source of truth: rebuild state, resume, repair a crashed turn
  - [ ] Compact context without breaking `tool_use` / `tool_result` pairs
  - [ ] Handle interjections and cancellation without leaving the conversation invalid

## Layout

| File | What it does |
|---|---|
| `workspace.py` | `Workspace`: path confinement, `read_file` / `write_file` / `edit_file` (unique string replace) / `list_files`, allowlisted `run_command` with timeout |
| `tools.py` | Tool schemas the model sees, and the dispatcher that turns errors into `is_error` results |
| `permissions.py` | `PermissionGate`: `tool(pattern)` rules, deny → ask → allow precedence, injectable approver, fail-closed default |
| `session.py` | `SessionLog` (append-only JSONL), `rebuild_messages`, dangling tool-call repair |
| `compaction.py` | Size estimate, safe cut point, deterministic summarizer, replayable compaction |
| `llm.py` | `ScriptedLLM` (deterministic fake) and optional `AnthropicLLM` |
| `agent.py` | The loop: budgets, interjections, cancellation, permission checks, logging |
| `demo.py` | Copies `sample_repo/` to a temp dir and fixes its bug in two phases (budget stop, then resume) |
| `sample_repo/` | A deliberately buggy `stats.py` and its failing `test_stats.py` |

## Run

```bash
cd projects/07-mini-coding-agent
uv sync
uv run python main.py     # offline demo with a scripted fake model
uv run pytest             # 26 tests, offline, no API key
```

The demo never edits the committed `sample_repo/`: it copies it to a temporary directory and prints the workspace and session-log paths, so you can open `session.jsonl` afterwards and read every event.

Optional real model (Anthropic API):

```bash
export ANTHROPIC_API_KEY=...            # never commit keys
export AGENT_MODEL=claude-opus-5-5      # optional; this is the default
AGENT_PROVIDER=anthropic uv run python main.py
```

The real model is only used when you select it explicitly with `AGENT_PROVIDER=anthropic`.

No API key? See [Running Projects with a Local Model (Ollama)](../../docs/projects/local-models.md) · [中文](../../docs/zh/projects/local-models.md).

## Safety notes

This is a teaching harness, not a sandbox.

- Path checks and the command allowlist run *inside* the same process as the agent. They stop mistakes, not a determined attacker.
- An allowlisted command can still do anything its program can do. `pytest` imports and runs the workspace's Python code, so a malicious repo can run arbitrary code through it. Real harnesses add an OS-level sandbox (Seatbelt, bubblewrap, containers, VMs) on top of permission rules.
- The argument check rejects absolute paths and `..`, but it does not understand every program's flags.
- The demo approver approves everything that reaches "ask". Replace it with a real prompt before pointing the agent at anything you care about.
- Run the real-model mode only on throwaway copies of code.

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Remove the `edit_file(test_*)` deny rule and write a fake model that edits the test | |
| | Set `max_context_chars=1500` in the demo | |
| | Kill the process between phase 1 and phase 2 by hand, then resume from the log | |

## Questions to explore

- Which events would you need to add to the log to replay a run *without* re-executing tools?
- Where would you put an LLM-based summarizer, and how would you keep compaction deterministic for tests?
- How would you run `run_command` inside a container while keeping file tools on the host?
- What should happen to an interjection that arrives while a tool is running for ten minutes?
