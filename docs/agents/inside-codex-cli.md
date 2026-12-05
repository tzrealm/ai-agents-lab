# Inside OpenAI Codex CLI

> **TL;DR**: Codex CLI is OpenAI's open-source (Apache-2.0) coding agent, written mostly in Rust. Its harness design centers on two separate knobs: a **sandbox mode** (`read-only`, `workspace-write`, `danger-full-access`) that the operating system enforces, and an **approval policy** (`on-request`, `never`, or granular) that decides when to ask a human. Configuration is layered TOML (CLI flags over trusted project `.codex/config.toml` over profiles over `~/.codex/config.toml` over system config), project instructions come from `AGENTS.md`, sessions are JSONL rollout files you can resume or fork, MCP servers plug in as tools, and `codex exec` plus the Codex SDK expose the same agent to scripts.

## Background and motivation

Comparing two harnesses that solve the same problems is the fastest way to tell design choices from necessities. Codex CLI is a good contrast to [Claude Code](./inside-claude-code): it is open source, so for some behaviors we can cite the code as well as the docs, and its permission model is organized differently.

Sources: the [openai/codex](https://github.com/openai/codex) repository (language and license from GitHub's metadata: Rust, Apache-2.0) and the official docs linked from its `docs/` folder. At the time of writing, `developers.openai.com/codex/...` links redirect to `learn.chatgpt.com/docs/...`; this article cites the `developers.openai.com` URLs that the repo uses. Codex changes quickly. One example: the docs now say `approval_policy = "untrusted"` is retired and `codex exec --full-auto` is no longer supported, both of which appear in older tutorials.

## Core concepts

### Two knobs: sandbox and approvals

```mermaid
flowchart TB
    M[Model proposes<br/>a command] --> R{"Exec policy<br/>rules"}
    R --> A{"Approval<br/>policy"}
    A -->|needs approval| H[Ask the user]
    A -->|auto| S["Run in sandbox<br/>(OS-enforced)"]
    H -->|approved| S
    H -->|denied| D[Report to model]
    S --> O[Output to model]
```

The [agent approvals and security](https://developers.openai.com/codex/agent-approvals-security) and [sandboxing](https://developers.openai.com/codex/sandboxing) pages describe:

| Sandbox mode | What the agent can do |
|---|---|
| `read-only` | "inspect files, but it can't edit files or run commands without approval" |
| `workspace-write` | "read files, edit within the workspace, and run routine local commands inside that boundary" |
| `danger-full-access` | "runs without sandbox restrictions" (no filesystem or network boundary) |

| Approval policy | Meaning |
|---|---|
| `on-request` | Commands the sandbox allows run without approval; others go through approval (TODO: verify the exact escalation behavior) |
| `never` | No approval prompts (`-a never`) |
| `{ granular = { ... } }` | Keep some prompt categories interactive and auto-reject others |
| `untrusted` | Retired; the docs warn it "can prevent either client from starting" |

Documented presets:

| Intent | Flags |
|---|---|
| Auto (default preset) | `--sandbox workspace-write --ask-for-approval on-request` |
| Safe read-only browsing | `--sandbox read-only --ask-for-approval on-request` |
| Read-only CI | `--sandbox read-only --ask-for-approval never` |
| Dangerous full access | `--dangerously-bypass-approvals-and-sandbox` (alias `--yolo`), marked not recommended |

The separation is the interesting design idea. The sandbox answers "what can this process physically do?" and the approval policy answers "when do we interrupt a human?" You can, for example, run fully unattended (`never`) yet still be safe-ish because the sandbox is `read-only`. Codex also has execution-policy rules for allowing or prompting on specific commands ([rules](https://developers.openai.com/codex/exec-policy)); this article does not cover their syntax.

### Platform-native sandboxing

Codex enforces the sandbox with each operating system's own mechanism rather than a container:

| Platform | Mechanism (per docs and source) |
|---|---|
| macOS | Seatbelt, "works out of the box using the built-in Seatbelt framework"; `codex-core` expects `/usr/bin/sandbox-exec` |
| Linux / WSL2 | bubblewrap for filesystem and namespace isolation plus seccomp for syscall filtering; uses `bwrap` from `PATH` or a bundled copy. Landlock remains as a legacy implementation |
| Windows | A native Windows sandbox in PowerShell; the Linux implementation under WSL2 |

The Linux details come from the [`codex-linux-sandbox` README](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox): "The helper uses bubblewrap for filesystem and namespace isolation, and seccomp for syscall filtering", and its seccomp module "retains the legacy Landlock filesystem implementation." The [`codex-core` README](https://github.com/openai/codex/tree/main/codex-rs/core) adds that in `workspace-write` the Seatbelt profile keeps `.git`, the resolved gitdir, and `.codex` read-only, so the agent can edit your code but not rewrite your repository metadata or its own config.

Writable locations beyond the workspace go in `sandbox_workspace_write.writable_roots`; outbound network inside `workspace-write` is controlled by `sandbox_workspace_write.network_access` ([config reference](https://developers.openai.com/codex/config-reference)). TODO: verify the default value of `network_access`; the reference page did not state it when this was written. `codex sandbox` runs any command inside the same sandboxes, which is handy for testing a policy.

### Layered configuration

[Config basics](https://developers.openai.com/codex/config-basic) gives the precedence, highest first:

1. CLI flags and `-c`/`--config` overrides
2. Project `.codex/config.toml` files, closest wins (trusted projects only)
3. Profile files selected with `--profile name` (`~/.codex/name.config.toml`)
4. User config `~/.codex/config.toml`
5. Cloud-managed defaults, when delivered for the signed-in workspace
6. System config `/etc/codex/config.toml` on Unix
7. Built-in defaults

The trust rule matters for security: "Codex loads project `.codex/` layers only when you trust the project." A cloned repository can't silently loosen your sandbox. Claude Code has a comparable workspace-trust step for project settings ([Permissions](https://code.claude.com/docs/en/permissions)).

Model providers are configurable too: `model_provider` defaults to `openai`, and `model_providers.<id>` defines custom providers, with `openai`, `ollama`, and `lmstudio` reserved as built-ins.

### AGENTS.md

[AGENTS.md](https://developers.openai.com/codex/guides/agents-md) is Codex's instruction file. Codex reads a global `~/.codex/AGENTS.override.md` or `AGENTS.md`, then walks from the project root down to the working directory, taking at most one file per directory (`AGENTS.override.md`, then `AGENTS.md`, then configured fallback names). Files are concatenated root-down, so "files closer to your current directory override earlier guidance because they appear later in the combined prompt." The combined size is capped by `project_doc_max_bytes`, 32 KiB by default. `/init` scaffolds one.

### MCP, sessions, and slash commands

- **MCP**: `codex mcp add <name> -- <command>` or a `[mcp_servers.<name>]` table; STDIO and streamable HTTP transports, OAuth via `codex mcp login`, and `enabled_tools` / `disabled_tools` filters ([MCP](https://developers.openai.com/codex/mcp)).
- **Sessions**: sessions are saved as rollout files; in the source, the rollout crate stores them under a `sessions` subdirectory of the Codex home ([`codex-rs/rollout`](https://github.com/openai/codex/tree/main/codex-rs/rollout)). `codex resume` continues a session; `codex fork` creates "a new chat, preserving the original transcript"; `--ephemeral` skips saving rollout files.
- **Slash commands** include `/compact` (summarize to free context), `/permissions`, `/review`, `/init`, `/mcp`, `/diff`, `/model`, `/new`, `/resume`, and `/fork` ([CLI reference](https://developers.openai.com/codex/cli/reference)).

### Non-interactive mode and the SDK

[`codex exec`](https://developers.openai.com/codex/noninteractive) runs a task without the TUI. "By default, `codex exec` runs in a read-only sandbox"; scripts that need edits pass `--sandbox workspace-write`. `--json` turns stdout into a JSONL event stream (`thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, `error`), `--output-schema` requests schema-conforming final output, and `codex exec resume --last "..."` continues a previous run.

The [Codex SDK](https://developers.openai.com/codex/sdk) ships as `@openai/codex-sdk` (TypeScript) and `openai-codex` (Python). The Python SDK "controls the local Codex app-server over JSON-RPC."

## Code example

A project-scoped config that keeps the default sandbox, allows network for package installs, and adds an MCP server. Key names are from the official config reference; values are illustrative.

```toml
# .codex/config.toml  (only loaded once you trust the project)
sandbox_mode = "workspace-write"
approval_policy = "on-request"

[sandbox_workspace_write]
network_access = true
writable_roots = ["../shared-fixtures"]

[mcp_servers.docs]
command = "npx"
args = ["-y", "@upstash/context7-mcp"]
```

Scripting with the TypeScript SDK, from the official docs:

```ts
import { Codex } from "@openai/codex-sdk";

const codex = new Codex();
const thread = codex.startThread();
const result = await thread.run("Make a plan to diagnose and fix the CI failures");
console.log(result.finalResponse);
// later: codex.resumeThread(threadId, { sandboxMode: "workspace-write" })
```

## Common misconceptions

::: warning "Approval policy never means no safety"
`never` only removes prompts. The sandbox still applies. The dangerous combination is removing both, which is what `--dangerously-bypass-approvals-and-sandbox` does.
:::

::: warning "A repo's .codex/config.toml always applies"
Project layers load only for trusted projects. That's deliberate: otherwise cloning a repo could grant its agent `danger-full-access`.
:::

::: warning "Old flags still work"
Several flags and values from early Codex tutorials (`--full-auto` on `codex exec`, `approval_policy = "untrusted"`) are documented as unsupported or retired. Check the current docs before copying a config.
:::

## Discussion questions

- Codex separates "what the process can do" (sandbox) from "when to ask" (approval policy). Claude Code combines rules, modes, and an optional sandbox. What does each design make easier?
- Why keep `.git` read-only inside a writable workspace? What attack or accident does it prevent?
- `codex exec` defaults to read-only while the interactive preset is `workspace-write`. Why might a harness pick a stricter default for unattended runs?

## References

- OpenAI, [openai/codex](https://github.com/openai/codex) (GitHub), including [`codex-rs/linux-sandbox`](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox) and [`codex-rs/core`](https://github.com/openai/codex/tree/main/codex-rs/core)
- OpenAI, [Agent approvals and security](https://developers.openai.com/codex/agent-approvals-security) and [Sandboxing](https://developers.openai.com/codex/sandboxing)
- OpenAI, [Config basics](https://developers.openai.com/codex/config-basic) and [Config reference](https://developers.openai.com/codex/config-reference)
- OpenAI, [AGENTS.md](https://developers.openai.com/codex/guides/agents-md), [MCP](https://developers.openai.com/codex/mcp), [Non-interactive mode](https://developers.openai.com/codex/noninteractive), [Codex SDK](https://developers.openai.com/codex/sdk), [CLI reference](https://developers.openai.com/codex/cli/reference)
