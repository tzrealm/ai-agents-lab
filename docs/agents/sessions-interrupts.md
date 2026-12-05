# Session Logs, Resume, and Interrupts

> **TL;DR**: Treat the session as an **append-only event log** and the in-memory conversation as a cache you can rebuild from it. That one decision gives you resume after a crash, forking to try another approach, replay for debugging and evals, and an audit trail. The hard parts are the edges: a tool call that started but never logged a result, a user who types a correction mid-task, a cancel that lands between two tool calls, and work that keeps running in the background.

## Background and motivation

A long coding task can take hundreds of model calls. Processes get killed, laptops sleep, networks drop, users change their minds. If the agent's state lives only in a Python list, any of these loses the work. If the state lives in a log on disk, you can pick it up again.

Production harnesses document exactly this design. Claude Code: "Each message, tool use, and result is written to a plaintext JSONL file under `~/.claude/projects/`, which enables rewinding, resuming, and forking sessions" ([How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)). Pi: "Persistent sessions are JSONL files. Each tree entry has an ID and refers to its parent" ([How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md)). Codex saves "session rollout files" that `codex resume` and `codex fork` read ([CLI reference](https://developers.openai.com/codex/cli/reference)). DeepSeek Harness's `core/session` owns "the append-only log" ([architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md)).

## Core concepts

### The log is the source of truth

```mermaid
flowchart LR
    L[Agent loop] -->|append| G[("session.jsonl")]
    G -->|replay| R[rebuild_messages]
    R --> Q[Messages for<br/>next request]
    G --> F["Fork<br/>(copy prefix)"]
    G --> D["Debug / eval<br/>replay"]
    G --> A[Audit]
```

The rules that make this work are general design techniques, not any product's documented internals:

| Rule | Why |
|---|---|
| Append, never rewrite | A crash can only lose the last line, never corrupt history |
| Log before you act on it | The model's tool request is logged before the tool runs, so a crash mid-tool is detectable |
| Log decisions, not just data | Compaction, permission decisions, interjections are events, so replay reproduces the exact context |
| One rebuild function | Resume, fork, and replay all call it, so they can't drift apart |
| Tolerate a torn last line | If the final line isn't valid JSON, drop it and keep the rest |

Event types in our project:

| Event | Model input? | Purpose |
|---|---|---|
| `session_start` | — | Task and system prompt |
| `user_message`, `interjection` | Yes | What the user said, including mid-task |
| `assistant_message` | Yes | Model output, including `tool_use` blocks |
| `tool_results` | Yes | All results for one turn, in one message |
| `compaction` | Yes (replayed) | Summary and cut point |
| `permission`, `run_end` | No | Audit trail and run status |

### Resume and fork

**Resume** reopens the same session and keeps appending. **Fork** copies history into a new session and leaves the original unchanged. The products document the same split: Claude Code's `--continue`/`--resume` reopen "under the same session ID", while `--fork-session` or `/branch` "copies the history into a new session ID"; Codex has `codex resume` and `codex fork`; Pi has `/fork` and `/clone` plus `/tree`, which moves within a single session file because "Pi stores entries as a tree, so returning to an earlier point does not erase the branch you leave."

A tree-shaped log is the general form: each entry points to its parent, the "active branch" is what gets sent to the model, and a fork is just a new leaf. Pi also notes that compaction "does not delete the original session entries"; the summary replaces older messages only in future requests.

### Partial state: the dangling tool call

The most important edge case. The model asked for a tool, the harness logged that request, then the process died. Is the file written? Did the deploy run? You don't know.

Two rules handle it:

1. On resume, every `tool_use` without a logged result gets a synthetic error result such as "Interrupted … its effect is unknown; re-check the state before retrying." The conversation is valid again (the API requires every `tool_use` to have a `tool_result`), and the model is told to verify rather than blindly repeat.
2. Prefer idempotent tools so that repeating is harmless. See [Fault tolerance](./fault-tolerance).

Claude Code documents a related choice for `claude -p` after SIGTERM: it "records the command as killed in the session", and on resume "leaves the interrupted turn as it is, and your next prompt drives the conversation", unless `CLAUDE_CODE_RESUME_INTERRUPTED_TURN=1` is set ([headless](https://code.claude.com/docs/en/headless)).

### Interjections: the user speaks mid-task

Users will type while the agent works. A harness has to decide when that text reaches the model. Claude Code documents two options: `Esc` "to stop Claude immediately. The running tool call is canceled", or typing a correction, which is queued and read "as soon as those calls finish, within the same turn" ([How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)). Pi distinguishes **steering** messages, which "enter after the current assistant turn", from **follow-up** messages, which "enter after the agent has finished its pending work."

The general technique: put user input in a queue; drain it at a safe point (before the next model call), append it after the pending tool results (tool results must come first in a user message), and log it as an event so replay includes it.

### Cancellation

```mermaid
sequenceDiagram
    participant U as User
    participant H as Harness
    participant T as Tool
    H->>T: run tool 1
    U->>H: cancel
    T-->>H: result 1
    H->>H: tool 2 gets a Cancelled result
    H->>H: log tool_results
    H->>H: log run_end (cancelled)
```

Cancel at safe points, and close every open `tool_use` with a result (real or "Cancelled by the user"), so the log stays resumable. A cancel that leaves a half-written turn is just a crash with extra steps.

### Background tasks

Some work outlives a turn: dev servers, watch builds, long test suites, subagents. Claude Code's Bash tool can `run_in_background: true`, managed with `/tasks`; in `claude -p` the run waits for background work and, by default, stops it "after 10 minutes of continuous idle waiting" ([Tools reference](https://code.claude.com/docs/en/tools-reference), [headless](https://code.claude.com/docs/en/headless)). The design questions are the same everywhere: where does the output go (a file the agent can read later), how is completion reported back into the session (as an event), and who kills it when the session ends. Longer-running architectures are covered in [Async and event-driven agents](./async-architecture).

### Replay for debugging and evals

A complete log lets you:

- **Re-render** a run to see exactly what the model saw at step 37, compaction included.
- **Re-drive** a run with a fake model that returns the logged assistant messages, to test harness changes without API calls.
- **Branch** from step N with a different prompt or model to compare outcomes, which is the core of trajectory-level [evaluation](./evaluating-agents).

## Code example

From [`07-mini-coding-agent`](/projects/07-mini-coding-agent). The log appends one JSON object per line and tolerates a torn last line:

<<< @/../projects/07-mini-coding-agent/session.py#log

Rebuilding the conversation from events, including replayed compaction and repair of a dangling tool call:

<<< @/../projects/07-mini-coding-agent/session.py#rebuild

Resume is then a few lines: rebuild, make the log agree with any repair, and re-enter the loop:

<<< @/../projects/07-mini-coding-agent/agent.py#resume

The demo stops after a three-call budget, then a *new* `Agent` object resumes from the file and finishes the fix.

## Common misconceptions

::: warning "Saving the messages list is the same as a session log"
A snapshot loses the order of events, the permission decisions, and anything that happened between snapshots. An append-only log can produce any snapshot; a snapshot can't produce the log.
:::

::: warning "Resume means retry the last step"
Retrying a non-idempotent tool (send email, deploy, migrate) can do it twice. Mark interrupted calls as unknown and let the model check the state first.
:::

::: warning "Compaction deletes history"
It shouldn't. Compact what you *send*, not what you *store*. Keep the original events and log the compaction as an event, so replay reproduces both the full history and the compacted context.
:::

## Discussion questions

- Which tools in your agent are not idempotent, and what should resume do with each of them?
- If an interjection arrives while a ten-minute test suite is running, should the harness cancel the tests, wait, or deliver the message early? What would you log?
- What would you need to add to our log format to support Pi-style tree branching in a single file?

## References

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works) (sessions, interrupt and steer)
- Anthropic, [Run Claude Code programmatically](https://code.claude.com/docs/en/headless) (SIGTERM, resume, background tasks at exit)
- Anthropic, [Tools reference](https://code.claude.com/docs/en/tools-reference) (background commands)
- OpenAI, [Codex CLI reference](https://developers.openai.com/codex/cli/reference) and [Non-interactive mode](https://developers.openai.com/codex/noninteractive)
- Pi, [How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md) and [Sessions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sessions.md)
- DeepSeek Harness, [Architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md)
