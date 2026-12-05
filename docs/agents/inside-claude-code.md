# Inside Claude Code

> **TL;DR**: Claude Code is Anthropic's coding-agent harness: one agent loop with built-in file, shell, search, and web tools, wrapped in layered settings, allow/ask/deny permission rules, permission modes, an optional OS sandbox, JSONL session transcripts with resume and fork, automatic and manual compaction, and extension points (CLAUDE.md, skills, subagents, hooks, MCP, plugins). The same engine powers the terminal, IDEs, desktop, web, headless `claude -p`, and the Claude Agent SDK. This article maps each documented feature to the harness concept it implements.

## Background and motivation

[What Is a Harness](./what-is-a-harness) listed the parts every harness needs. Claude Code is a good first case study because its documentation is unusually explicit about how each part behaves. Everything below comes from the official docs at [code.claude.com/docs](https://code.claude.com/docs/en/overview), which change often; features and version numbers here reflect the docs as read in December 2026. Where this article generalizes beyond the docs, it says so.

## Core concepts

### Feature map

```mermaid
flowchart LR
    subgraph Context
        CM["CLAUDE.md"]
        SK[Skills]
        CP["/compact"]
    end
    subgraph Loop
        AL[Agent loop]
        SA[Subagents]
        TK[Task list]
    end
    subgraph Control
        PR[Permission rules]
        PM[Permission modes]
        HK[Hooks]
        SB[Sandbox]
    end
    subgraph State
        JS[(JSONL sessions)]
        CK[Checkpoints]
        WT[Worktrees]
    end
    Context --> AL
    AL --> Control
    AL --> State
    MCP[MCP servers] --> AL
```

| Harness concept | Claude Code feature | Key documented behavior |
|---|---|---|
| Agent loop | "Gather context, take action, verify results" | You can interrupt at any point; Claude adapts the phases to the task |
| Tools | `Read`, `Edit`, `Write`, `Bash`, `WebFetch`, `WebSearch`, `Agent`, `Skill`, `Monitor`, … | `Edit` is exact string replacement; `Bash` has a timeout and background mode |
| Planning | Task tools (`TaskCreate`, `TaskUpdate`, …) or `TodoWrite`; plan mode | Task tools are on by default only for some models |
| Context | CLAUDE.md, auto memory, skills, compaction, MCP tool search | Skills and MCP tool definitions load on demand |
| Delegation | Subagents, forks, agent teams | Own context window; summary returns to the parent |
| Permissions | allow / ask / deny rules, permission modes | deny → ask → allow, first match wins |
| Isolation | Bash sandbox, worktrees | Seatbelt on macOS, bubblewrap on Linux/WSL2 |
| Sessions | JSONL transcripts, `--resume`, `--fork-session`, checkpoints | Stored under `~/.claude/projects/` |
| Extensions | Hooks, skills, plugins, MCP | Hooks can block a tool call |
| Surfaces | Terminal, IDE, desktop, web, `claude -p`, Agent SDK | Same engine and config everywhere |

### Tools

The [tools reference](https://code.claude.com/docs/en/tools-reference) lists the exact tool names used in permission rules and hook matchers. A few design choices worth noticing:

- **Edits are exact string replacements.** "The Edit tool performs exact string replacement. It takes an `old_string` and a `new_string`", and `old_string` must match exactly once unless `replace_all` is set. A unique-match requirement forces the model to quote enough context, and a failure is reported instead of guessed at. Our [mini coding agent](/projects/07-mini-coding-agent) copies this design.
- **Search goes through the shell on Unix.** On macOS, Linux, and WSL, `Glob` and `Grep` are absent by default; Claude "searches with `find` and `grep` through the Bash tool instead", which run embedded `bfs` and `ugrep`. Searches then reach hooks and permission rules as `Bash` calls.
- **Shell commands are bounded.** The default Bash timeout is two minutes and the ceiling ten (configurable with `BASH_DEFAULT_TIMEOUT_MS` / `BASH_MAX_TIMEOUT_MS`). Long-running processes can run with `run_in_background: true` and be managed with `/tasks`.
- **Planning is a tool too.** `TaskCreate`, `TaskGet`, `TaskList`, and `TaskUpdate` manage the session task list, replacing the older `TodoWrite`. The docs note they are on by default only for some models, because "on newer models, Claude keeps track of multi-step work without a written checklist, and the tools' definitions and reminders take up context." That is a nice example of a harness feature being retired as models improve.

### Context: CLAUDE.md, skills, and compaction

[CLAUDE.md files](https://code.claude.com/docs/en/memory) carry instructions across sessions at four scopes: managed policy, user (`~/.claude/CLAUDE.md`), project (`./CLAUDE.md` or `./.claude/CLAUDE.md`), and local (`./CLAUDE.local.md`). Files from the working directory and its ancestors load at launch and are concatenated, not overridden; files in subdirectories load when Claude touches files there. `@path` imports pull in other files. If a repo has only an `AGENTS.md`, Claude Code reads that instead.

[Skills](https://code.claude.com/docs/en/skills) are `SKILL.md` files with YAML frontmatter under `.claude/skills/<name>/` or `~/.claude/skills/<name>/`. Only descriptions sit in context; "a skill's body loads only when it's used." Custom slash commands "have been merged into skills", so `/deploy` can be a skill. Skills follow the open [Agent Skills](https://agentskills.io) standard. See [Skills](./skills) for the general pattern.

When the context fills up, "Claude Code manages context automatically as you approach the auto-compact window. It compacts the conversation into a summary." You can steer it with `/compact focus on the API changes` or a "Compact Instructions" section in CLAUDE.md, and inspect usage with `/context` ([How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)). MCP tool definitions "are deferred by default and loaded on demand via tool search". See [Context compaction](./context-compaction).

### Subagents and parallel work

[Subagents](https://code.claude.com/docs/en/sub-agents) are Markdown files with frontmatter (`name`, `description`, `tools`, `model`, …) in `.claude/agents/` or `~/.claude/agents/`. Built-ins include `Explore`, `Plan`, and a general-purpose agent. A subagent "works in its own context window"; its tool calls stay out of the parent's context and the parent gets a summary. A **fork** instead starts with a copy of the conversation. By default a subagent can spawn its own subagents "up to three layers below the main conversation." Setting `isolation: worktree` runs a subagent in a temporary git worktree. Agent teams coordinate several full sessions; see [Subagents](./subagents) and [Agent teams](./agent-teams).

[Worktrees](https://code.claude.com/docs/en/worktrees) give parallel sessions separate checkouts: `claude --worktree feature-auth` creates `.claude/worktrees/feature-auth/` on a branch `worktree-feature-auth`. While isolated, Claude Code blocks edits and commands that target the main checkout.

### Permissions, modes, and the sandbox

[Permission rules](https://code.claude.com/docs/en/permissions) use `Tool(specifier)` syntax such as `Bash(npm run test *)` or `Read(./.env)`. "Rules are evaluated in order: deny, then ask, then allow. The first match in that order determines the outcome, and rule specificity doesn't change the order." Rules from every settings scope merge, and a deny anywhere wins.

Permission modes set the baseline: `default` (Manual), `acceptEdits`, `plan`, `auto` (a background classifier reviews actions), `dontAsk` (auto-deny anything that would prompt), and `bypassPermissions`, which the docs say to use "only in isolated environments like containers or VMs." `Shift+Tab` cycles modes in the CLI.

The [Bash sandbox](https://code.claude.com/docs/en/sandboxing) is off by default. When enabled, it uses Seatbelt on macOS and bubblewrap on Linux and WSL2, restricts writes to the working directory (plus added directories and `$TMPDIR`), and routes network traffic through a proxy that checks hostnames against allowed domains. It covers shell commands only: "Claude's file tools, MCP servers, and hooks run outside it." It is built on the open-source [`@anthropic-ai/sandbox-runtime`](https://github.com/anthropics/sandbox-runtime). Details in [Permissions, Approvals, and Sandboxing](./permissions-sandboxing).

### Hooks, MCP, and plugins

[Hooks](https://code.claude.com/docs/en/hooks) run at lifecycle events such as `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PreCompact`, `Stop`, and `SessionEnd`. Command hooks get JSON on stdin; "exit with code 2 to block the action", or print JSON with a `permissionDecision`. Hook types include `command`, `http`, `mcp_tool`, `prompt`, and `agent`. A `PreToolUse` hook cannot override a matching deny or ask rule.

[MCP](https://code.claude.com/docs/en/mcp) connects external tool servers (see [MCP](./mcp)). [Plugins](https://code.claude.com/docs/en/plugins) package skills, agents, hooks, and MCP servers as one unit with a `.claude-plugin/plugin.json` manifest, installed from marketplaces.

### Sessions and headless mode

Each message, tool use, and result "is written to a plaintext JSONL file under `~/.claude/projects/`". `--continue`/`--resume` append to the same session ID; `--fork-session` or `/branch` copy history into a new ID. Checkpoints snapshot edited files so `Esc` twice can rewind; they don't cover remote side effects. More in [Session Logs, Resume, and Interrupts](./sessions-interrupts).

[Headless mode](https://code.claude.com/docs/en/headless) is `claude -p "..."` with `--output-format text|json|stream-json`, `--allowedTools`, `--permission-mode`, and `--json-schema` for structured output. The [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview) (`claude-agent-sdk` for Python, `@anthropic-ai/claude-agent-sdk` for TypeScript) exposes the same loop as a library.

## Code example

A minimal Agent SDK program, adapted from the [official quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart). Note that the harness, not your code, executes the tools.

```python
import asyncio
from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, ResultMessage

async def main():
    async for message in query(
        prompt="Review utils.py for bugs that would cause crashes. Fix any issues you find.",
        options=ClaudeAgentOptions(
            allowed_tools=["Read", "Glob"],   # pre-approved tools
            permission_mode="acceptEdits",    # auto-approve file edits
        ),
    ):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if hasattr(block, "text"):
                    print(block.text)
        elif isinstance(message, ResultMessage):
            print(f"Done: {message.subtype}")

asyncio.run(main())
```

And a project `.claude/settings.json` that expresses least privilege as data:

```json
{
  "permissions": {
    "allow": ["Bash(npm run test *)", "Bash(git diff *)"],
    "ask": ["Bash(git push *)"],
    "deny": ["Read(./.env)", "Read(./secrets/**)", "Bash(curl *)"]
  }
}
```

## Common misconceptions

::: warning "CLAUDE.md can forbid dangerous actions"
CLAUDE.md shapes behavior but "they aren't enforced configuration. To block an action regardless of what Claude decides, use a PreToolUse hook" or a permission rule ([Memory](https://code.claude.com/docs/en/memory)).
:::

::: warning "Permission rules and the sandbox are the same thing"
Rules decide which tool calls Claude Code will attempt; the sandbox is OS enforcement around shell commands. The docs recommend both "for defense-in-depth, since sandbox restrictions still apply even if a prompt injection bypasses Claude's decision-making." A `Bash(curl *)` deny rule, for example, doesn't match `sh -c "curl …"`; the sandbox network allowlist does.
:::

::: warning "Checkpoints make everything undoable"
Checkpoints only cover file edits. "Actions that affect remote systems (databases, APIs, deployments) can't be checkpointed."
:::

## Discussion questions

- Why might Claude Code route search through `Bash` on Unix instead of dedicated `Grep`/`Glob` tools? What does that change for permission rules?
- The task-list tools are now off by default for newer models. What other harness features might become unnecessary as models improve, and which never will?
- When would you choose a subagent, a fork, or a separate worktree session?

## References

- Anthropic, [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- Anthropic, [Tools reference](https://code.claude.com/docs/en/tools-reference)
- Anthropic, [Configure permissions](https://code.claude.com/docs/en/permissions) and [Sandboxing](https://code.claude.com/docs/en/sandboxing)
- Anthropic, [Hooks reference](https://code.claude.com/docs/en/hooks)
- Anthropic, [Memory (CLAUDE.md)](https://code.claude.com/docs/en/memory), [Skills](https://code.claude.com/docs/en/skills), [Subagents](https://code.claude.com/docs/en/sub-agents)
- Anthropic, [Worktrees](https://code.claude.com/docs/en/worktrees), [Plugins](https://code.claude.com/docs/en/plugins)
- Anthropic, [Run Claude Code programmatically](https://code.claude.com/docs/en/headless) and [Agent SDK quickstart](https://code.claude.com/docs/en/agent-sdk/quickstart)
- Anthropic, [sandbox-runtime](https://github.com/anthropics/sandbox-runtime) (GitHub)
