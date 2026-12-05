# Permissions, Approvals, and Sandboxing

> **TL;DR**: A tool's **capability** is what it could do; a **permission** is whether this particular call may run. Harnesses separate the two with layers: allow / ask / deny rules evaluated by the harness, approval modes that decide when a human is interrupted, and a sandbox enforced by the operating system (process, container, or VM) that still holds when the rules or the model are wrong. Add network egress control, keep secrets out of reach rather than out of the prompt, and log every decision so you can audit it.

## Background and motivation

A coding agent needs a shell. A shell can do anything your user account can: delete files, read `~/.ssh`, push to production, exfiltrate a token with `curl`. You can't remove that capability without making the agent useless, so you need a separate layer that decides, call by call, what is allowed.

That layer has to work when the model is confused, and also when it is being manipulated. [Prompt injection](./security) means any text the agent reads (a README, an issue, a web page, a test fixture) may contain instructions. Claude Code's docs make the point directly: use permissions and sandboxing together "for defense-in-depth, since sandbox restrictions still apply even if a prompt injection bypasses Claude's decision-making" ([Permissions](https://code.claude.com/docs/en/permissions)).

## Core concepts

### Capability is not permission

```mermaid
flowchart LR
    M[Model requests<br/>a tool call] --> V[Validate input]
    V --> R{"Rules<br/>deny / ask / allow"}
    R -->|deny| X[Error to model]
    R -->|ask| H{Approver}
    H -->|no| X
    H -->|yes| E
    R -->|allow| E[Execute]
    E --> S["Sandbox<br/>(OS-enforced)"]
    S --> L[(Audit log)]
    X --> L
```

| Layer | Question it answers | Enforced by | Survives a confused model? | Survives a malicious one? |
|---|---|---|---|---|
| Tool design | What can this tool do at all? | Harness code | Yes | Partly |
| Permission rules | May this call run? | Harness | Yes | Mostly, if rules are tight |
| Approval | Does a human agree? | Human + harness | Yes | Depends on the human |
| Sandbox | What can the process physically reach? | OS kernel / hypervisor | Yes | Yes, within its boundary |
| Prompt instructions | What should the model try? | Nothing | No | No |

The last row is there to make a point: text in the system prompt or CLAUDE.md is guidance, not control. Claude Code: "Permission rules are enforced by Claude Code, not by the model."

### Rules: allow, ask, deny

Most harnesses converge on three effects matched against a tool name plus a pattern on its input:

| Harness | Syntax example | Precedence | No match |
|---|---|---|---|
| Claude Code | `Bash(npm run test *)`, `Read(./.env)` | deny → ask → allow, first match; specificity ignored | Depends on tool type and mode |
| opencode | `"git push *": "deny"` under `shell` | Last matching rule wins | `ask` |
| Codex CLI | Sandbox mode + approval policy + exec-policy rules | See [Inside Codex CLI](./inside-codex-cli) | Per approval policy |
| Our project | `run_command(pytest*)` | deny → ask → allow | `ask`, fail closed without an approver |

Claude Code's documentation spells out why deny-first is useful: "A broad deny rule like `Bash(aws *)` blocks every matching call, including calls that also match a narrower allow rule like `Bash(aws s3 ls)`." Rules from every settings scope merge, and "if a tool is denied at any level, no other level can allow it."

Pattern matching on command strings is weaker than it looks. Claude Code warns that a deny rule "doesn't match the same program by path or inside `sh -c`", and recommends pairing it with the sandbox network allowlist. That's the general lesson: string rules catch mistakes; only the sandbox catches evasion.

### Approval modes

Modes set the default answer for everything the rules don't decide:

| Style | Claude Code | Codex CLI | Goose |
|---|---|---|---|
| Ask for most actions | `default` (Manual) | `read-only` + `on-request` | Manual Approval |
| Auto-accept edits only | `acceptEdits` | — | — |
| Plan / read-only | `plan` | `read-only` sandbox | — |
| Classifier decides | `auto` | `approvals_reviewer=auto_review` | Smart Approval |
| Never ask, deny instead | `dontAsk` | `-a never` (sandbox still applies) | — |
| Everything allowed | `bypassPermissions` | `--yolo` | Completely Autonomous |

The docs of both Claude Code and Codex reserve the last row for isolated environments. Unattended runs (CI, scheduled jobs) need a decision for "ask" when nobody is there; failing closed (deny and tell the model) is the safe default, and it's what Claude Code's `dontAsk` and our project's gate without an approver do.

### Least privilege in practice

Least privilege is a general security principle, not a feature of any one product. For agents it means:

- **Narrow tools beat broad tools.** A `run_tests` tool is easier to permit than `bash`. Our project maps an allowlisted name like `pytest` to a fixed argv chosen by the harness and runs it without a shell, so `&&` and `|` are just arguments.
- **Confine paths by resolving them.** Resolve the real path (following `..` and symlinks) and check it is inside the workspace, rather than string-matching the input.
- **Protect the agent's own controls.** Codex's Seatbelt profile keeps `.git` and `.codex` read-only even in `workspace-write` ([codex-core README](https://github.com/openai/codex/tree/main/codex-rs/core)). Claude Code treats `.git` and `.claude` as protected paths. An agent that can edit its own config can grant itself permissions.
- **Don't let the agent edit the oracle.** If the goal is "make the tests pass", deny edits to the tests. Our demo does exactly that.

### Sandboxing levels

| Level | Examples | Isolation | Cost |
|---|---|---|---|
| In-process checks | Path confinement, command allowlist | Only against mistakes | Free |
| OS process sandbox | macOS Seatbelt; Linux bubblewrap, seccomp, Landlock | Filesystem and network limits for child processes | Low; native |
| Container | Docker (OpenHands option, Pi's plain-Docker pattern) | Separate filesystem and process namespace, shared kernel | Medium; needs images |
| VM / micro-VM | Pi's Gondolin micro-VM extension, cloud sandboxes | Separate kernel | Higher; strongest |

Claude Code's Bash sandbox and Codex CLI both use OS-native sandboxes: Seatbelt on macOS, bubblewrap on Linux (Codex adds seccomp and keeps Landlock as a legacy path) ([Claude Code sandboxing](https://code.claude.com/docs/en/sandboxing), [codex-linux-sandbox](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox)). Note what Claude Code's covers: "shell commands only. Claude's file tools, MCP servers, and hooks run outside it". Every harness has a boundary like that; know where yours is.

### Network egress and secrets

- **Egress**: Claude Code's sandboxed commands have "no direct route to the network"; a proxy outside the sandbox checks each hostname against allowed and denied domains, and the allowlist starts empty. Codex's `workspace-write` exposes a `network_access` switch. Blocking egress is what turns a leaked secret from a breach into a non-event.
- **Secrets**: keep them out of reach, not just out of the prompt. Claude Code's sandbox by default still allows reading the whole computer except certain denied directories, and the docs warn this "still allows reading credential files"; add `Read` deny rules and sandbox read restrictions for them. Codex's `shell_environment_policy.inherit` (`all`, `core`, `none`) controls which environment variables subprocesses inherit. opencode's base policy asks before reading `*.env` files.
- **Credentials for the harness itself** (API keys) should live in the parent process, not in files the agent can read.

### Auditing

Log every permission decision with the tool, the subject, the effect, and the reason, next to the tool call in the session log. Then "why did the agent delete that?" has an answer, and the same records feed [evals](./evaluating-agents). Hooks give another audit point: Claude Code's `PreToolUse` and `PermissionRequest` hooks see every call before it runs ([Hooks](https://code.claude.com/docs/en/hooks)).

## Code example

The permission gate from [`07-mini-coding-agent`](/projects/07-mini-coding-agent): fixed deny → ask → allow precedence, an injectable approver, and fail-closed when nobody can answer.

<<< @/../projects/07-mini-coding-agent/permissions.py#gate

The demo configuration. The deny rules stop the agent from "fixing" the tests and from reading `.env` files:

<<< @/../projects/07-mini-coding-agent/demo.py#gate_config

## Common misconceptions

::: warning "Ask mode is safe because I approve everything"
Approval fatigue is real: after the twentieth prompt people click yes. Prompts are most useful when rare. Use allow rules for safe, frequent actions so that the remaining prompts mean something.
:::

::: warning "A deny rule on curl blocks network access"
It blocks commands whose text matches. `python -c "import urllib…"`, a full path to `curl`, or `sh -c` can do the same thing. Network policy belongs in the sandbox or the network, not in string matching.
:::

::: warning "Containers make bypass mode safe"
A container limits the blast radius on the host, but anything mounted (your repo, your SSH agent, a cloud credential in an env var) is still in reach. Decide what goes into the container as carefully as what the agent may do inside it.
:::

## Discussion questions

- Write deny / ask / allow rules for an agent that may run tests, read the repo, and open a pull request but never push to `main`. Which of them can be bypassed by a clever command?
- Your CI job runs an agent with no human present. What should "ask" mean there?
- Which of your secrets would a sandboxed `cat` still be able to read today?

## References

- Anthropic, [Configure permissions](https://code.claude.com/docs/en/permissions), [Sandboxing](https://code.claude.com/docs/en/sandboxing), [Hooks](https://code.claude.com/docs/en/hooks)
- OpenAI, [Agent approvals and security](https://developers.openai.com/codex/agent-approvals-security), [Sandboxing](https://developers.openai.com/codex/sandboxing), [Config reference](https://developers.openai.com/codex/config-reference)
- OpenAI, [codex-rs/linux-sandbox](https://github.com/openai/codex/tree/main/codex-rs/linux-sandbox) and [codex-rs/core](https://github.com/openai/codex/tree/main/codex-rs/core) READMEs
- opencode, [Permissions](https://opencode.ai/docs/permissions/)
- Goose, [Permission modes](https://goose-docs.ai/docs/guides/managing-tools/goose-permissions)
- Pi, [README: Permissions & Containerization](https://github.com/earendil-works/pi)
- Anthropic, [sandbox-runtime](https://github.com/anthropics/sandbox-runtime)
