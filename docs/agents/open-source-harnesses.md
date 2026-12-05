# Open-Source Harnesses Compared

> **TL;DR**: Open-source coding-agent harnesses solve the same problems as Claude Code and Codex CLI with very different philosophies. Aider edits through text formats and leans on git; opencode and Cline are full agents with allow/ask/deny style approvals; Goose is built around MCP extensions and permission modes; Pi is deliberately minimal and has no permission system at all, pushing isolation to containers; DeepSeek Harness makes every part, including the agent loop, a replaceable plugin; OpenHands focuses on running agents in different backends such as Docker. Reading them side by side shows which harness features are essential and which are product choices.

## Background and motivation

The two products in the previous articles are polished but opinionated. Open-source harnesses let you read the loop, see how provider adapters are written, and copy patterns into your own agents. They also disagree with each other in instructive ways, for example on whether permissions belong in the harness at all.

Scope and sourcing: each project below is described only from its own README and official docs, read in December 2026. These projects move fast (several were renamed or moved organizations recently), so treat specifics as a snapshot and check the linked sources. Where a cell says "not covered", the sources read for this article didn't say; it doesn't mean the feature is absent. Zero2Agent's [agent basics course](https://onefly.top/zero2Agent/learn-agent-basic/index.html) (Chinese) also discusses several of these harnesses.

## Core concepts

### The landscape

| Harness | Language, license | Surfaces | One-line philosophy |
|---|---|---|---|
| [Aider](https://github.com/Aider-AI/aider) | Python, Apache-2.0 | Terminal, IDE via comments | "AI pair programming in your terminal", git-centric |
| [opencode](https://github.com/anomalyco/opencode) | TypeScript, MIT | Terminal, desktop, web | "The open source coding agent" |
| [Cline](https://github.com/cline/cline) | TypeScript, Apache-2.0 | VS Code, JetBrains, CLI, desktop, SDK | Human-in-the-loop agent in your IDE |
| [Goose](https://github.com/aaif-goose/goose) | Rust, Apache-2.0 | Desktop, CLI, ACP | General-purpose agent, extensible through MCP |
| [Pi](https://github.com/earendil-works/pi) | TypeScript, MIT | Terminal, print/JSON, RPC, SDK | "A minimal, extensible agent harness" |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | TypeScript, MIT | Web, desktop, headless, SDK, ACP | "Everything is a plugin" (developer preview) |
| [OpenHands](https://github.com/OpenHands/OpenHands) | TypeScript (repo), MIT | Agent Canvas web UI, self-hosted backends | Run many agents on local, Docker, VM, or cloud backends |

Languages and licenses come from GitHub repository metadata.

### Comparison on harness dimensions

| Dimension | Aider | opencode | Goose | Pi | DeepSeek Harness |
|---|---|---|---|---|---|
| **Loop design** | Chat turns; the model replies with edits in a text edit format, Aider applies them, can lint/test after each change | Built-in `build` (full access) and `plan` (read-only) agents, plus a `general` subagent | Agent loop over MCP tools; oi-kit composes "a state machine, operations, tools, model providers, and context management" | Turn = model response, then tool calls, then another turn if needed; steering and follow-up messages queue between turns | A step is one model request plus its tools; the loop itself (`core/agent-loop`) is a replaceable plugin |
| **Tools / edits** | Edit formats: `whole`, `diff` (search/replace), `diff-fenced`, `udiff`, architect `editor-*` | `read`, `edit` (covers edit/write/patch), `glob`, `grep`, `shell`, `webfetch`, … | Extensions (MCP servers) | Default `read`, `bash`, `edit`, `write`; more via extensions | Scoped tool registry with a "guarded execution pipeline" |
| **Providers** | "Can connect to almost any LLM, including local models" | "Built-in support for many LLM providers" | Multiple model providers; can run some local models in-process | `pi-ai`: "Unified multi-provider LLM API (OpenAI, Anthropic, Google, etc.)" | Model adapters are plugins in the base bundle |
| **Extensibility** | Not covered | MCP servers, plugins, custom agents | MCP extensions, custom distributions, ACP | TypeScript extensions register tools, commands, providers, event handlers, UI; skills, prompt templates, packages | Cordis plugins contribute services, typed events, and reversible effects; profiles and bundles |
| **Permissions / sandbox** | Not covered (git makes changes reversible) | allow / ask / deny per action, **last matching rule wins**, default `ask`; `shell` runs with host authority | Modes: Completely Autonomous (default), Manual Approval, Smart Approval; per-tool settings | **None built in**; containerize with Docker, a micro-VM extension, or a policy sandbox | Sandbox and approval policy plugins in the base bundle; docs warn they "do not guarantee isolation" |
| **Context** | Repo map of key symbols, ranked by a file dependency graph, budget `--map-tokens` (default 1k) | Not covered | oi-kit includes conversation compaction | Auto and manual `/compact`; summary replaces older messages in requests, originals stay in the session | Prompt sections and tool schemas assembled by `core/system-prompt` |
| **Sessions** | Git commits are the durable record | Not covered | Resume "from the persisted conversation" | JSONL tree: `/tree`, `/fork`, `/clone`; branch summaries | Append-only session log of `SessionEvent`s |

Cline's README describes "human-in-the-loop approval" for creating files, running commands, and browsing, bring-your-own-key providers, and an SDK that powers all its surfaces; OpenHands' Agent Canvas can drive OpenHands, Claude Code, Codex, Gemini CLI, Pi, OpenCode, "or any agent with Agent-Client Protocol (ACP)", and offers a run mode inside a Docker sandbox. They are left out of the wide table to keep it readable.

[OpenClaw](https://github.com/openclaw/openclaw) is related but different: a personal assistant gateway for chat channels in which "models and agent harnesses (Claude, Codex, local models) are plugins you can swap". Pi's README points to it as "a real-world integration." It is a consumer of harnesses rather than a coding agent.

### Patterns worth noticing

```mermaid
flowchart LR
    A["Permissions in<br/>the harness"] --- B["opencode, Goose,<br/>Cline, Claude Code"]
    C["Permissions in<br/>the environment"] --- D["Pi: containers,<br/>micro-VMs"]
    E["Both"] --- F["Codex CLI,<br/>DeepSeek Harness"]
```

1. **Where enforcement lives is a real design choice.** Pi states plainly: "Pi does not include a built-in permission system … By default, it runs with the permissions of the user and process that launched it." opencode has rules but warns that `shell` "runs with the host user's filesystem, process, and network authority." Codex CLI and Claude Code combine rules with OS sandboxes. See [Permissions, Approvals, and Sandboxing](./permissions-sandboxing).
2. **Rule precedence differs.** opencode applies the *last* matching rule, so specific exceptions go after broad rules. Claude Code evaluates deny, then ask, then allow regardless of order. Both are defensible, but a policy written for one is wrong in the other.
3. **The protocol layer is converging.** Goose (`goose acp`), DeepSeek Harness (an ACP server profile), and OpenHands (ACP agents) all speak the Agent Client Protocol, so front ends and harnesses can be mixed. MCP is near-universal for tools.
4. **Event streams are the API.** Pi has a JSON mode that "writes agent events as JSONL" and an RPC mode over stdin/stdout; DeepSeek Harness distinguishes durable session events from live agent events; Codex has `exec --json`; Claude Code has `stream-json`. A harness that emits a clean event stream gets IDE, web, and CI surfaces almost for free.
5. **Sessions are trees, not lines.** Pi stores "messages and events in a session" as a tree and sends only the active branch to the model. Claude Code and Codex offer fork. See [Session Logs, Resume, and Interrupts](./sessions-interrupts).
6. **Edits are text protocols.** Aider's search/replace blocks, Claude Code's exact-match `old_string`, Codex's `apply_patch` crate: all avoid asking the model to rewrite whole files.

## Code example

The same least-privilege intent ("read freely, ask before editing, never push") in two rule dialects. Claude Code rules evaluate deny first; opencode's last match wins. Treat these as sketches and check each project's docs for exact keys.

```jsonc
// Claude Code: .claude/settings.json
{ "permissions": {
    "allow": ["Read", "Bash(git status *)", "Bash(git diff *)"],
    "ask":   ["Edit"],
    "deny":  ["Bash(git push *)"] } }
```

```jsonc
// opencode: opencode.jsonc (V2 action names; last matching rule wins)
{ "$schema": "https://opencode.ai/config.json",
  "permissions": {
    "edit": "ask",
    "shell": { "*": "ask", "git status *": "allow", "git diff *": "allow", "git push *": "deny" } } }
```

TODO: verify the exact opencode V2 JSON shape against [opencode permissions](https://opencode.ai/docs/permissions/); the action names and wildcard semantics above are from that page, the nesting is illustrative.

## Common misconceptions

::: warning "Open source means safe to run on my laptop"
Being able to read the code doesn't sandbox it. DeepSeek Harness's own safety notice says the project "has not undergone a security audit" and recommends "a disposable virtual machine, container, or dedicated environment." Pi recommends containerization for stronger boundaries.
:::

::: warning "All harnesses mean the same thing by 'ask'"
In opencode `ask` waits for the client; in Goose's Smart Approval the harness decides what counts as risky; in Claude Code `dontAsk` mode auto-denies anything that would ask. Read the semantics, not the keyword.
:::

::: warning "Feature count is the measure of a harness"
Pi "skips features like sub-agents and plan mode" on purpose and lets users add them as extensions. A smaller core can be easier to audit and adapt.
:::

## Discussion questions

- Pi pushes all isolation to the environment. When is that better than in-harness permission rules?
- If you were writing a policy linter, how would you translate deny-first rules into last-match-wins rules safely?
- DeepSeek Harness makes the agent loop itself a plugin. What would you swap first, and what invariants must any replacement loop keep?

## References

- Aider, [README](https://github.com/Aider-AI/aider), [Repository map](https://aider.chat/docs/repomap.html), [Edit formats](https://aider.chat/docs/more/edit-formats.html)
- opencode, [README](https://github.com/anomalyco/opencode), [Docs](https://opencode.ai/docs/), [Permissions](https://opencode.ai/docs/permissions/)
- Cline, [README](https://github.com/cline/cline), [Docs](https://docs.cline.bot/)
- Goose, [README](https://github.com/aaif-goose/goose), [Permission modes](https://goose-docs.ai/docs/guides/managing-tools/goose-permissions)
- Pi, [README](https://github.com/earendil-works/pi), [How Pi works](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/how-pi-works.md), [Sessions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/sessions.md)
- DeepSeek Harness, [README](https://github.com/deepseek-ai/deepseek-harness), [Architecture](https://github.com/deepseek-ai/deepseek-harness/blob/main/docs/architecture.md), [Safety](https://github.com/deepseek-ai/deepseek-harness/blob/main/SAFETY.md)
- OpenHands, [README](https://github.com/OpenHands/OpenHands)
- OpenClaw, [README](https://github.com/openclaw/openclaw)
- Zero2Agent, [Agent basics course](https://onefly.top/zero2Agent/learn-agent-basic/index.html) (Chinese)
