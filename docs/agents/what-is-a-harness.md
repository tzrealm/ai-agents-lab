# What Is a Harness

> **TL;DR**: A harness is the runtime around the model: it runs the loop, executes tools, decides what goes into the context, enforces permissions, records the session, loads extensions, and serves one or more user interfaces. The model chooses the next action; the harness decides what that action is allowed to touch and what the model sees afterwards. Coding agents are the most successful agents so far largely because their harnesses give the model fast, objective feedback: compilers, tests, linters, and `git diff`.

## Background and motivation

In [Core Components](./core-components) the control loop got one row in a table. In a product like Claude Code or Codex CLI that row is most of the code. The model call is one line; everything around it (tool execution, permission prompts, context limits, crash recovery, a terminal UI, an IDE plugin, a CI mode) is the harness.

Claude Code's own documentation uses the word this way: "Claude Code is the layer around the model that provides the tools and manages the context the model sees. This surrounding layer is what the term agentic harness refers to." ([How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works))

Studying harnesses matters even if you never build a coding agent. The same problems (what may this tool do, what happens when the context fills up, how do I resume after a crash, how does a human interrupt) show up in every production agent. Coding agents just hit them first and hardest.

## Core concepts

### The parts of a harness

```mermaid
flowchart TB
    UI["UI surfaces<br/>CLI / IDE / web / CI"] --> L[Agent loop]
    L --> M[Model API]
    M --> L
    L --> P[Permission gate]
    P --> T[Tool runtime]
    T --> S["Sandbox<br/>(OS-enforced)"]
    S --> E["Files, shell,<br/>network"]
    T --> L
    L <--> C[Context manager]
    L --> G[(Session log)]
    X["Extensions<br/>hooks / skills / MCP"] -.-> L
    X -.-> T
```

| Part | Responsibility | Typical design questions |
|---|---|---|
| **Agent loop** | Call the model, run requested tools, feed results back, stop | Stop conditions? Step, time, cost budgets? Parallel tool calls? |
| **Tool runtime** | Implement and execute tools (read, edit, shell, search, web) | How are edits applied? Timeouts? How much output goes back? |
| **Context manager** | Decide what the model sees each turn | System prompt, project instruction files, compaction, on-demand loading |
| **Permission gate** | Decide whether *this* call may run | Allow / ask / deny rules, modes, who approves |
| **Sandbox** | Enforce limits outside the model's control | Process, container, or VM? Network egress? |
| **Session log** | Record everything that happened | Resume, fork, replay, audit |
| **Extensions** | Let users add behavior without forking the harness | Hooks, plugins, skills, MCP servers, subagents |
| **UI surfaces** | Present the same loop in different places | Terminal, IDE, desktop, web, headless/CI, SDK |

Each later article in this stage takes one or two rows apart: [permissions and sandboxing](./permissions-sandboxing), [sessions and interrupts](./sessions-interrupts), and two product case studies, [Claude Code](./inside-claude-code) and [Codex CLI](./inside-codex-cli).

### One runtime, many surfaces

Both major products document a single engine behind several front ends. Claude Code says "each surface connects to the same underlying Claude Code engine, so your repo's CLAUDE.md files, settings, and MCP servers work across all of them" ([Overview](https://code.claude.com/docs/en/overview)). Its headless mode (`claude -p`) and the Claude Agent SDK expose that same loop to scripts. Codex CLI similarly ships `codex exec` for non-interactive use and a local app server; its Python SDK "controls the local Codex app-server over JSON-RPC" ([Codex SDK](https://developers.openai.com/codex/sdk)).

The design lesson: keep the loop, tools, permissions, and session format in a core that knows nothing about rendering. Each surface then becomes a thin client that sends user input and renders events.

### Why coding agents work so well

The [compounding-errors](./why-demos-break) argument says long tasks fail unless the agent can detect and fix its own mistakes. Software engineering is unusually good at providing that signal:

| Feedback source | What it tells the agent | Speed |
|---|---|---|
| Type checker / compiler | The code is structurally wrong, with a file and line | Seconds |
| Unit tests | Behavior is wrong, often with the expected value | Seconds to minutes |
| Linters and formatters | Style and some bug classes | Seconds |
| `git diff` / `git status` | Exactly what changed | Instant |
| Version control itself | Any change can be undone | Instant |

Claude Code describes its loop as three blended phases: gather context, take action, verify results ([How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)). The third phase is cheap and objective in a code repository. Most other domains (writing, research, customer support) lack a "run the tests" step, which is one reason they need evals and human review (stage 8). This is a general observation, not a claim from any vendor.

### Harness vs framework vs SDK

The words overlap, so here is how this wiki uses them:

| Term | What you get | You still write | Examples |
|---|---|---|---|
| **Model SDK** (client library) | Typed API calls, streaming, retries | The whole loop, tools, permissions | Anthropic and OpenAI Python SDKs |
| **Agent framework** | Building blocks: graphs, state, tool abstractions, memory | Tools, policies, UI; you compose the runtime | LangGraph ([stage 5](./langgraph)) |
| **Harness** | A complete, opinionated runtime with tools, permissions, sessions, UI | Configuration, instructions, extensions | Claude Code, Codex CLI, opencode, Pi |
| **Agent SDK on a harness** | The harness's loop and tools as a library | Your app around it | Claude Agent SDK, Codex SDK |

Anthropic's own comparison makes the same split: the Agent SDK is "a library that runs the Claude Code binary" with built-in tools, permissions, sessions, and hooks, whereas with the Client SDK "you write the tool loop yourself" ([Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)). See also [SDKs compared](./sdk-comparison).

## Code example

A harness in miniature. The model call is one line; the rest is harness.

```python
def run(task, llm, tools, gate, log, max_steps=20):
    messages = [{"role": "user", "content": task}]
    log.append("user_message", text=task)
    for _ in range(max_steps):                      # loop + budget
        messages = maybe_compact(messages, log)     # context manager
        turn = llm.complete(SYSTEM, TOOL_SCHEMAS, messages)
        log.append("assistant_message", content=turn.content)
        messages.append({"role": "assistant", "content": turn.content})
        calls = [b for b in turn.content if b["type"] == "tool_use"]
        if not calls:
            return turn                             # model says it's done
        results = []
        for call in calls:
            decision = gate.check(call)             # permission gate
            output, is_error = (tools.run(call) if decision.allowed   # tool runtime
                                else (f"Denied: {decision.reason}", True))
            results.append({"type": "tool_result", "tool_use_id": call["id"],
                            "content": output, "is_error": is_error})
        log.append("tool_results", content=results) # session log
        messages.append({"role": "user", "content": results})
    return "Stopped: step budget exhausted"
```

The project [`07-mini-coding-agent`](/projects/07-mini-coding-agent) implements every line of this with real confinement, an allow/ask/deny gate, a JSONL log with resume, and compaction.

## Common misconceptions

::: warning "The harness is just a while loop"
The loop is ten lines. Production harnesses spend their complexity on the edges: permission rules that hold when the model is wrong, sandboxes that hold when the permission rules are wrong, sessions that survive crashes, context that survives long tasks, and extension points that don't bypass any of the above.
:::

::: warning "Instructions in the prompt are a security boundary"
Claude Code's docs are explicit that CLAUDE.md files are "context, not enforced configuration" and that "permission rules are enforced by Claude Code, not by the model" ([Memory](https://code.claude.com/docs/en/memory), [Permissions](https://code.claude.com/docs/en/permissions)). Anything that must hold belongs in harness code or the OS, not in text the model reads.
:::

::: warning "A better model makes the harness less important"
A better model makes better decisions inside the harness. It doesn't stop a prompt-injected web page from asking for `rm -rf`, doesn't resume a crashed session, and doesn't fit a 2 MB log into the context window.
:::

## Discussion questions

- Pick an agent you use. Which of the eight harness parts in the table is weakest, and how would you notice?
- What would the "run the tests" equivalent be for a research agent or a support agent?
- If you had to support CLI, IDE, and web from one codebase, where would you draw the boundary between core and surface?

## References

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- Anthropic, [Claude Code overview](https://code.claude.com/docs/en/overview)
- Anthropic, [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- OpenAI, [Codex CLI repository](https://github.com/openai/codex) and [Codex SDK](https://developers.openai.com/codex/sdk)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Zero2Agent, [Agent basics course](https://onefly.top/zero2Agent/learn-agent-basic/index.html) (Chinese)
