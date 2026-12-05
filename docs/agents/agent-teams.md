# Agent Teams and Communication Protocols

> **TL;DR**: When agents work as peers instead of as a lead with subagents, they need explicit coordination: a **shared task board** they claim work from, **message passing** with structured formats, **handoffs** that transfer control of a conversation, and — across organizations — standard protocols such as **A2A**. When they work in parallel on the same codebase, each needs its own **isolated workspace** (e.g. one git worktree per agent). Coordination is the hard part; design it as carefully as an API.

## Background and motivation

[Subagents](./subagents) are a hierarchy: the main agent hands out a task and waits for one result. That covers a lot, but some work doesn't fit:

- A **support conversation** that should move from a triage agent to a billing specialist, who then talks to the user directly.
- A **team of coding agents** each owning a module, who need to tell each other "I changed the interface you depend on".
- An agent at one company that needs to ask an agent **at another company** to do something, without either seeing the other's internals.

Each of these needs a way for agents to share state and talk. The patterns are old ideas from distributed systems — work queues, mailboxes, contracts, isolation — applied to LLM agents.

## Core concepts

### Four coordination styles

| Style | Who holds control | State shared via | Example |
|---|---|---|---|
| **Orchestrator / subagents** | The lead, always | Task description in, result out | [Orchestrator-workers](./orchestrator-evaluator) |
| **Handoff** | Passes from agent to agent | The conversation history | Triage → refund agent |
| **Shared task board** | Each agent claims its own work | A task list with states and dependencies | A team of coding agents |
| **Message passing / protocol** | Each agent is independent | Structured messages | A2A between services |

### Shared task boards

A task board is a work queue that agents read and write. Each task has an id, a description, a **state**, an **owner**, and **dependencies**.

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Blocked: has open deps
    Blocked --> Pending: deps done
    Pending --> InProgress: agent claims
    InProgress --> Completed: agent finishes
    InProgress --> Pending: agent gives up
    Completed --> [*]
```

The hard parts are the same as in any concurrent system:

- **Atomic claiming**: two agents must not grab the same task. Use a lock, a database transaction, or compare-and-set.
- **Dependencies**: a task stays blocked until its prerequisites are done.
- **Stale ownership**: an agent that crashes or stops early leaves a task "in progress" forever. Add timeouts or a supervisor that reassigns.
- **Granularity**: too small and coordination overhead dominates; too large and agents work too long without checking in.

Claude Code's experimental [agent teams](https://code.claude.com/docs/en/agent-teams) feature is a concrete example. One session is the **team lead**; **teammates** are separate Claude Code instances, each with its own context window. They coordinate through a **shared task list** (tasks are pending, in progress, or completed, and can depend on other tasks) and a **mailbox** for direct messages between agents. Task claiming uses file locking to prevent two teammates from claiming the same task. The docs suggest starting with 3–5 teammates, warn that token costs scale with the number of teammates, and recommend splitting work so each teammate owns a different set of files.

### Message passing and structured protocols

Free-text chat between agents is easy to start and hard to rely on. Treat agent messages like an API:

- **Typed messages**: `{"type": "task_result", "task_id": "...", "status": "done", "summary": "...", "artifacts": [...]}` rather than prose.
- **Explicit intent**: request, response, status update, shutdown request — each with its own schema.
- **Validation**: reject malformed messages at the boundary instead of letting the next model guess.
- **Trust**: a message from another agent is **input, not authority**. Claude Code's docs note that a teammate's message can't answer a permission prompt on the user's behalf — the same principle belongs in any system ([Security](./security)).

### Handoffs

A **handoff** transfers the conversation itself to another agent. In the [OpenAI Agents SDK](https://openai.github.io/openai-agents-python/handoffs/), handoffs are exposed to the model **as tools**: a handoff to an agent named "Refund Agent" becomes a tool called `transfer_to_refund_agent`. When the model calls it, the receiving agent takes over.

```python
from agents import Agent, handoff

billing_agent = Agent(name="Billing agent")
refund_agent = Agent(name="Refund agent")

triage_agent = Agent(
    name="Triage agent",
    handoffs=[billing_agent, handoff(refund_agent)],
)
```

By default the receiving agent sees the **full previous conversation**. The SDK lets you change that with an `input_filter` (for example, removing tool calls from the history), attach structured metadata with `input_type`, and run a callback with `on_handoff`. If you want a specialist's help *without* giving up control, the docs point to agents-as-tools (`Agent.as_tool`) instead.

```mermaid
flowchart LR
    U[User] --> T[Triage agent]
    T -->|transfer_to_<br/>refund_agent| R[Refund agent]
    T -->|transfer_to_<br/>billing_agent| B[Billing agent]
    R --> U2[Reply to user]
    B --> U2
```

### A2A: agents across boundaries

[MCP](./mcp) connects an agent to **tools and data**. The **Agent2Agent (A2A) protocol** connects an agent to **other agents** that may be built by different teams on different frameworks, treating each as opaque — no shared memory, tools, or internal logic. Google announced A2A in April 2025 and it moved to the Linux Foundation in June 2025; the [official site](https://a2a-protocol.org/latest/) now lists it as part of the Agentic AI Foundation and describes an A2A v1.0 specification with SDKs in several languages.

Core concepts from the [A2A key concepts page](https://a2a-protocol.org/latest/topics/key-concepts/):

| Concept | What it is |
|---|---|
| **Agent Card** | JSON metadata: identity, endpoint URL, capabilities, skills, auth requirements |
| **Task** | A stateful unit of work with an id and lifecycle, for long-running or multi-turn work |
| **Message** | One turn of communication, with role `user` or `agent` |
| **Part** | Content inside a message or artifact: text, raw bytes, a URL, or structured data |
| **Artifact** | A deliverable produced by a task, made of parts, can be streamed |

Communication runs over HTTP(S) with JSON-RPC 2.0 payloads; long tasks can be followed by polling, by streaming (Server-Sent Events), or by push notifications to a webhook.

### Isolation for parallel agents

Parallel agents that **write** need separate workspaces, or they overwrite each other's changes. Options, from light to heavy:

| Isolation | Protects against | Cost |
|---|---|---|
| File ownership rules | Two agents editing one file | Discipline only; easy to violate |
| **Git worktree per agent** | Conflicting edits in the working tree | Cheap; one checkout per branch, merge later |
| Container / VM per agent | Conflicting processes, ports, dependencies | Heavier, slower to start |

```bash
# One branch and directory per agent; they share the same .git object store
git worktree add ../feature-auth -b agent/auth
git worktree add ../feature-billing -b agent/billing
# ...agents work in parallel, then you review and merge each branch
git worktree remove ../feature-auth
```

Claude Code supports this directly: a subagent definition can set `isolation: worktree` to run in its own git worktree, and the docs describe running multiple sessions in [worktrees](https://code.claude.com/docs/en/worktrees). Isolation moves conflicts to **merge time**, where they're visible and reviewable, instead of letting them happen silently mid-task. For running untrusted code, see [Permissions and sandboxing](./permissions-sandboxing).

## Code example

A minimal thread-safe task board with atomic claiming and dependencies — the core of any "agent team".

```python
import threading
from dataclasses import dataclass, field

@dataclass
class Task:
    id: str
    description: str
    deps: set[str] = field(default_factory=set)
    state: str = "pending"          # pending | in_progress | completed
    owner: str | None = None

class TaskBoard:
    def __init__(self, tasks: list[Task]) -> None:
        self.tasks = {t.id: t for t in tasks}
        self._lock = threading.Lock()

    def claim_next(self, agent: str) -> Task | None:
        """Atomically claim the first unblocked pending task."""
        with self._lock:
            for task in self.tasks.values():
                deps_done = all(self.tasks[d].state == "completed" for d in task.deps)
                if task.state == "pending" and deps_done:
                    task.state, task.owner = "in_progress", agent
                    return task
            return None

    def complete(self, task_id: str, agent: str) -> None:
        with self._lock:
            task = self.tasks[task_id]
            if task.owner != agent:
                raise PermissionError(f"{agent} does not own {task_id}")
            task.state = "completed"
```

Each agent runs a loop: `claim_next` → do the work in its own context (and its own worktree) → `complete` → repeat until nothing is left.

## Common misconceptions

::: warning "Agents will self-organize if you let them chat"
Unstructured agent chat tends to drift, duplicate work, or stall. Teams that work have a task board, ownership rules, and a lead or supervisor that resolves conflicts.
:::

::: warning "A2A replaces MCP"
They solve different problems: MCP connects an agent to tools and data, A2A connects agents to agents. Many systems use both.
:::

::: warning "Handoffs and subagents are the same thing"
A subagent returns a result to its caller, who stays in charge. A handoff gives the conversation to another agent, which talks to the user from then on.
:::

::: warning "Worktrees make parallel edits safe"
They prevent agents from clobbering each other's files mid-task. They don't prevent **semantic** conflicts — two branches that each work alone but break when merged. You still need tests and review at merge time.
:::

## Discussion questions

- Design the message schema for "I changed an interface another agent depends on". What fields does the receiver need?
- What should happen to a task whose owner has been silent for 10 minutes?
- When would you choose a handoff over agents-as-tools for a support bot?
- What information in an A2A Agent Card would you want before letting your agent delegate to an external one?

## References

- Claude Code docs, [Orchestrate teams of Claude Code sessions](https://code.claude.com/docs/en/agent-teams) (experimental)
- Claude Code docs, [Create custom subagents](https://code.claude.com/docs/en/sub-agents) and [worktrees](https://code.claude.com/docs/en/worktrees)
- OpenAI Agents SDK, [Handoffs](https://openai.github.io/openai-agents-python/handoffs/)
- [A2A Protocol](https://a2a-protocol.org/latest/) and [Key concepts](https://a2a-protocol.org/latest/topics/key-concepts/)
- Linux Foundation, [Linux Foundation Launches the Agent2Agent Protocol Project](https://www.linuxfoundation.org/press/linux-foundation-launches-the-agent2agent-protocol-project-to-enable-secure-intelligent-communication-between-ai-agents) (June 2025)
- Git docs, [git-worktree](https://git-scm.com/docs/git-worktree)
