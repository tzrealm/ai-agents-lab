# Subagents and Context Isolation

> **TL;DR**: A **subagent** is an agent the main agent spawns for one subtask, with a **fresh context window**, its own prompt, and often a **restricted toolset**. It does the noisy work — reading files, searching, running commands — and returns only a **condensed result**. That keeps the main context clean and focused, at the cost of extra tokens and of the subagent not knowing anything you didn't tell it.

## Background and motivation

An agent's context window fills up fast. One codebase search can return thousands of lines; a web search returns whole pages; a failed build dumps a long log. All of it stays in the history and competes for the model's attention on every later turn. [Context compaction](./context-compaction) is one answer: summarize history after the fact. **Subagents** are the other: never let the noise in.

The idea is the same as calling a function. The caller passes arguments, the function uses local variables, and only the return value comes back. Everything the subagent read along the way is discarded when it finishes.

Coding agents made the pattern popular. Claude Code's documentation describes subagents as specialized assistants that each run in their own context window, with a custom system prompt, their own tool access, and permission rules, and that return a summary to the main conversation ([docs](https://code.claude.com/docs/en/sub-agents)).

## Core concepts

### The delegation contract

```mermaid
sequenceDiagram
    participant M as Main agent
    participant S as Subagent
    participant T as Tools
    M->>S: task description
    Note over S: fresh context
    S->>T: search / read / run
    T-->>S: raw output (large)
    S->>T: more calls
    T-->>S: more output
    S-->>M: condensed result
    Note over M: only the result<br/>enters main context
```

| Part | Main agent's job | Subagent's job |
|---|---|---|
| **Input** | Write a complete task description: goal, constraints, what "done" looks like, return format | Work only from that description |
| **Tools** | Choose the smallest toolset that can do the task | Use only what it was given |
| **Output** | Specify the shape (bullets with citations, a verdict, file paths) | Return that shape, condensed |
| **Failure** | Decide what to do with "couldn't finish" | Report honestly instead of guessing |

### Fresh context: the benefit and the trap

A subagent starts with **none** of the main conversation. In Claude Code, each subagent invocation creates a new instance with fresh context; it doesn't see the parent's history unless the parent explicitly forks the conversation ([docs](https://code.claude.com/docs/en/sub-agents)).

That is the point — and the main failure mode. Everything the subagent needs must be in the task description. Compare:

```text
Bad:  "Look into the auth bug."
Good: "Find where session tokens are validated in src/auth/. The bug: users are
       logged out after exactly 60 minutes even with 'remember me' checked.
       Don't modify files. Return: the file paths and line numbers involved,
       and your best hypothesis in under 10 lines."
```

Cognition's [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents) puts the risk in terms of context: a subagent that sees only its subtask misreads it. That is why subagents work best for **well-defined questions** and **read-mostly work**, while edits stay with the agent that holds the full picture.

### Tool scoping per subagent

Because each subagent has its own tool list, you can apply least privilege per task:

| Subagent role | Tools | Why |
|---|---|---|
| Codebase explorer | read, search | Can't change anything |
| Test runner | shell (restricted), read | Runs tests, reports failures |
| Reviewer | read, diff | Fresh eyes; no edit rights |
| Web researcher | web search, fetch | Isolates untrusted web content from the main context |

The last row matters for [security](./security): a subagent that reads untrusted pages and returns a short summary limits how much injected text reaches the main agent — though a summary can still carry injected instructions, so it is not a complete defense.

### How Claude Code does it

Claude Code's [subagent docs](https://code.claude.com/docs/en/sub-agents) are a useful concrete reference:

- **Definition**: a Markdown file with YAML frontmatter; the body becomes the system prompt. `name` and `description` are required. Project-level files live in `.claude/agents/`, user-level in `~/.claude/agents/`.
- **Scoping fields**: `tools` (allowlist) or `disallowedTools` (denylist), `model` (e.g. a cheaper model for routine work), `permissionMode`, `mcpServers`, `skills`, `maxTurns`, and `isolation: worktree` to run in a separate git worktree.
- **Built-ins**: *Explore* (read-only codebase search), *Plan* (read-only research in plan mode), and *general-purpose* (all tools).
- **Delegation**: automatic, based on each subagent's `description`, or explicit when you ask for one by name.
- **Execution**: subagents can run in the foreground (blocking) or in the background (concurrently).

```markdown
---
name: code-reviewer
description: Reviews code for quality and best practices. Use proactively after code changes.
tools: Read, Glob, Grep
model: sonnet
---

You are a code reviewer. Analyze the code and provide specific,
actionable feedback on quality, security, and best practices.
```

The docs also give guidance on when **not** to use one: prefer the main conversation for frequent back-and-forth, iterative refinement, and multi-phase work where phases share a lot of context.

### Cost trade-offs

| You gain | You pay |
|---|---|
| Main context stays small → better focus on long tasks | Every subagent re-reads its own system prompt, tool definitions, and files |
| Parallel subagents cut wall-clock time | Total tokens go up (see the numbers in [Single vs multi-agent](./single-vs-multi-agent)) |
| Cheaper models for routine subtasks | A weaker model can return a worse summary — and the main agent can't see what it missed |
| Least-privilege tools per task | More configuration to maintain |

Rule of thumb: delegate when the subtask's **raw output is much larger than its useful result** — a search across a repo, reading a long document, running a test suite. Don't delegate a task whose result is about as long as the work itself.

## Code example

The project's research worker shows the whole contract in one function: a brand-new message list (isolation), one scoped tool, a search budget, and a condensed notes string as the only output.

<<< @/../projects/06-research-assistant/worker.py#loop

The task description is the subagent's entire world, so it spells out objective, format, and boundaries:

<<< @/../projects/06-research-assistant/prompts.py#worker_prompt

The project's tests assert the isolation property directly: each worker's first message contains only its own subtask, and no raw `tool_result` ever reaches the writer.

## Common misconceptions

::: warning "A subagent remembers what we discussed"
It starts from zero. If it needs a decision you made earlier, put that decision in the task description.
:::

::: warning "Subagents save tokens"
They save **main-context** tokens. Total tokens usually go up, because each subagent pays its own setup cost and does its own reading.
:::

::: warning "Delegate everything to keep the main agent clean"
Each delegation adds a lossy hand-off. Tightly coupled, iterative work is better done in one context.
:::

::: warning "A summary is always faithful"
The main agent trusts what comes back. Ask for evidence (paths, line numbers, citations) so the result can be checked.
:::

## Discussion questions

- What's the largest raw tool output your agent regularly sees? Would a subagent pay for itself there?
- Write a task description for a "find the root cause" subagent. What must it contain so the subagent can't misread the task?
- Which subagent roles in your system should be read-only, and how would you enforce it in code rather than in the prompt?
- How would you detect that a subagent's summary silently left out something important?

## References

- Claude Code docs, [Create custom subagents](https://code.claude.com/docs/en/sub-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Walden Yan (Cognition), [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents)
- Hands-on: [`06-research-assistant`](/projects/06-research-assistant)
