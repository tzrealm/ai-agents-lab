# Context Compaction

> **TL;DR**: Long agent runs outgrow their context. Compaction shrinks the history so the run can continue. The usual order runs from cheapest to most destructive: **clear old tool results** → **summarize older turns, keeping recent turns verbatim** → **start fresh from structured notes**. Every method loses something, so decide up front what must survive verbatim (the task, the plan, key facts) and test that it does.

## Background and motivation

[Context, State, and Memory](./context-state-memory) showed that the history only grows and is re-sent on every call. A coding agent that reads ten files and runs the tests a few times can fill a large context window in under an hour. Before the hard limit, it gets slower, more expensive, and, because of [context rot](./context-engineering), less reliable.

You can't just drop the oldest messages. The first message is usually the task, and tool calls must stay paired with their results. Compaction is the set of techniques that shrink history *on purpose*, keeping what the agent needs to continue.

## Core concepts

### When to compact

Compaction is triggered by a policy, not by an error:

- **Token threshold**: estimate the history size before each call; compact when it crosses a limit, set well below the model's window.
- **Event**: compact at natural boundaries, such as after a subtask completes or when the user starts a new topic.
- **On demand**: the user or the agent asks for it, as with a "compact" command in a coding harness.

Estimating tokens with a rough rule like "4 characters per token" is fine for triggers. For billing, use the API's reported usage or a token-counting endpoint.

### Four techniques, cheapest first

```mermaid
flowchart TB
    A["Over threshold?"] -->|no| Z[Call model]
    A -->|yes| B[Clear old<br/>tool results]
    B --> C{"Still over?"}
    C -->|no| Z
    C -->|yes| D[Summarize old turns<br/>keep recent verbatim]
    D --> Z
```

| Technique | What it does | What's lost | Cost |
|---|---|---|---|
| **Trim** | Drop the oldest messages (keep the task) | Everything dropped, with no trace | Free |
| **Clear tool results** | Replace old tool result content with a placeholder; keep the calls | Raw data; the agent can re-run the tool | Free |
| **Summarize** | Replace older turns with a summary; keep recent turns verbatim | Detail the summary didn't capture | One extra model call (or a deterministic summary) |
| **Structured notes / restart** | Start a fresh context from notes the agent maintained (plan, findings, progress log) | Whatever wasn't written down | Depends on note discipline |

**Clearing tool results** is often the best first move. Tool output is usually the bulk of the history, and once the agent has acted on it, the raw content is rarely needed again. Anthropic's [context engineering post](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) calls tool result clearing one of the lightest forms of compaction.

**Summarizing** is where judgment comes in. A good summary prompt asks for decisions made, facts learned (exact numbers, paths, names), what failed and why, and what remains. The same post suggests tuning summary prompts for recall first (capture everything that might matter), then trimming for precision.

### What must survive

Some things should never depend on a summarizer's judgment:

| Keep verbatim | Why |
|---|---|
| The original task | Summaries paraphrase, and paraphrased goals drift |
| The current plan / todo list | It is the agent's map of what's left ([Planning](./planning-reflection-loops)) |
| The last few turns | The agent's immediate working memory; also keeps tool call/result pairs intact |
| Hard constraints | "Never touch production", budgets, user preferences |

In the project, the compactor rebuilds the first message as *header + original task (verbatim) + current todo list + summary*, followed by the untouched recent turns.

### Keeping the message structure valid

Two structural rules make naive trimming fail:

1. **Tool call/result pairing.** A `tool_result` must follow the assistant turn containing its `tool_use`. Cutting between them produces an invalid request.
2. **Role alternation.** The history alternates user and assistant turns.

A simple fix is to choose the cut point so that the kept tail starts with an **assistant** message, and put the summary in a **user** message before it. The result is `user(summary)`, `assistant(...)`, `user(results)`, and so on, which is valid and never splits a pair.

### API-level options

Some providers now do parts of this server-side. Anthropic, for example, documents:

- **[Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)** (beta): rule-based clearing applied before the prompt reaches the model, such as clearing the oldest tool results past a token trigger while keeping the most recent few, or clearing old thinking blocks. Your client keeps the full history.
- **[Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction)** (beta): the API writes a summary that replaces older turns, either when you request it or automatically at a token threshold you configure. There are options for keeping recent turns verbatim.
- The client-side [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool), which the docs suggest pairing with context editing or compaction, so that important information is saved to memory files before it's cleared.

These features are in beta and change quickly. Check the current docs for parameter names and model support. Building it yourself once, as in the project, makes the trade-offs much easier to reason about when you adopt a managed version.

### Trade-offs and failure modes

- **Thrashing**: if the summary plus the kept tail is already near the threshold, you compact on every step. Compact down to a target well below the trigger (for example, half), or keep fewer recent turns.
- **Cache invalidation**: any edit to earlier context invalidates a cached prefix. Compact less often, by larger amounts. Anthropic's context-editing docs make the same point and offer a minimum-clear setting for it.
- **Summary drift**: summaries of summaries lose fidelity. Merge new notes into the previous summary rather than re-summarizing the summary text, and keep key facts in structured notes.
- **Silent loss**: the agent doesn't know what it forgot. Add a header saying the context was compacted, and keep the tools available so it can re-read sources.

## Code example

A two-stage compactor (simplified from the project's `memory.py`):

```python
def maybe_compact(memory, threshold=4000, keep_recent=4, keep_results=2):
    if estimate_tokens(memory.messages) <= threshold:
        return None
    # Stage 1: clear all but the newest tool results; keep the calls themselves.
    results = [b for m in memory.messages if m["role"] == "user" and isinstance(m["content"], list)
               for b in m["content"] if b["type"] == "tool_result"]
    for block in results[:-keep_results]:
        block["content"] = "[Old tool result cleared. Re-run the tool if needed.]"
    if estimate_tokens(memory.messages) <= threshold:
        return "cleared"
    # Stage 2: fold older turns into a summary; the tail must start with an assistant turn.
    cut = max(1, len(memory.messages) - keep_recent)
    while cut < len(memory.messages) and memory.messages[cut]["role"] != "assistant":
        cut += 1
    memory.summary = summarizer.summarize(memory.messages[1:cut], previous=memory.summary)
    head = f"[Context compacted]\nOriginal task:\n{memory.task}\n\nSummary:\n{memory.summary}"
    memory.messages = [{"role": "user", "content": head}] + memory.messages[cut:]
    return "summarized"
```

Tests in the project check the trigger, that recent turns stay verbatim, that roles still alternate, and that the task and todo list survive. See [`03-react-agent`](/projects/03-react-agent).

## Common misconceptions

::: warning "Compaction is just truncation"
Truncation drops information with no trace. Compaction tries to keep what matters in a smaller form and tells the agent that it happened.
:::

::: warning "A good summary loses nothing"
Every summary is lossy. Design for it: keep the task and plan verbatim, keep sources re-readable through tools, and evaluate long runs with compaction turned on.
:::

::: warning "Compact as late as possible"
Waiting until the window is almost full means the agent has already been working in a degraded, expensive context for a while. Trigger well before the limit.
:::

## Discussion questions

- Your agent read a 2,000-line file 30 steps ago and has since edited it. Should the old read be cleared, summarized, or kept? Why?
- How would you write an automated test that a summary kept "what matters"?
- What are the pros and cons of letting the agent itself decide when to compact?
- How does compaction interact with [session resume](./sessions-interrupts): what should be stored on disk, the full history or the compacted one?

## References

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025 — sections on compaction, note-taking, and tool result clearing
- Anthropic docs, [Compaction](https://platform.claude.com/docs/en/build-with-claude/compaction) and [Context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing)
- Anthropic docs, [Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
