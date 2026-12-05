# Capstone Project Guide

> **TL;DR**: The capstone brings the roadmap together into one agent product that someone could actually use. Build it in 11 milestones: write a PRD, design the architecture, then build the query engine, tools and skills, knowledge base, context and memory, permissions and sessions, hooks and commands, subagent orchestration, evals, and finally a web UI with a demo. Start from the stage projects instead of a blank page, keep the scope small, and let an eval suite be what tells you you're done.

## Background and motivation

Each stage of the roadmap teaches one idea in isolation. Real agent products fail at the **seams**: memory that breaks permissions, a subagent that blows the cost budget, a tool that works in tests but not behind a UI. The capstone is where you meet those seams on purpose.

The goal is a working product with a clear user, measured quality, and a demo you can show, not a huge feature list. A small agent that does one job reliably beats a sprawling one that demos well once (see [Why agent demos break](./why-demos-break)).

## How to use this guide

- Put your code in `projects/capstone-<name>/` (for example `projects/capstone-repo-doctor/`), copied from `projects/_template` like any other project.
- Work through the milestones in order, but keep each one **thin**. Get an end-to-end slice working early, then deepen it.
- Some milestones may not apply to your idea. Skip them on purpose and write down why in your PRD.
- Each milestone lists **what to build**, **done when**, and **where to read**.

```mermaid
flowchart LR
    M1[1 PRD] --> M2[2 Architecture]
    M2 --> M3[3 Query engine]
    M3 --> M4["4 Tools/skills"]
    M4 --> M5[5 Knowledge]
    M5 --> M6["6 Context/memory"]
    M6 --> M7[7 Permissions]
    M7 --> M8["8 Hooks/commands"]
    M8 --> M9[9 Subagents]
    M9 --> M10[10 Evals]
    M10 --> M11["11 UI + demo"]
    M10 -.->|"start early"| M3
```

The dotted line matters: write the first eval cases right after the query engine works, not at the end.

## Milestones

### 1. PRD: problem, users, success metrics

Write a one-page product requirements document before writing code.

```markdown
# <Capstone name>

## Problem
Who has this problem, how often, and what do they do today?

## Users and scenarios
- Primary user:
- 3–5 concrete scenarios (input → expected outcome)

## Why an agent?
Why not a fixed workflow or a single LLM call? (see Workflows vs agents)

## Scope
- In scope:
- Out of scope (explicitly):

## Success metrics
- Task success rate on the eval set: target __%
- Cost per task: ≤ $__ ; latency: ≤ __ s (p50)
- Safety: zero unapproved side effects in the eval set

## Risks
Irreversible actions, sensitive data, prompt injection sources
```

**Done when** a classmate can read it and predict what the demo will show. **Read**: [Workflows vs agents](./workflow-vs-agent), [What is an agent](./what-is-an-agent).

### 2. System architecture

Draw the components and the trust boundaries. Use this checklist:

| Question | Your answer |
|---|---|
| Which model(s) and SDK? | see [SDKs compared](./sdk-comparison) |
| Single agent or multi-agent? | see [Single vs multi-agent](./single-vs-multi-agent) |
| Which steps are fixed workflow, which are agentic? | see [Workflow patterns](./workflow-patterns) |
| Where does state live (session, memory, KB)? | |
| Which tools have side effects? Who approves them? | |
| Where does untrusted content enter? | see [Security](./security) |
| What is logged and traced? | see [Observability](./observability) |
| Sync request or background job? | see [Async architecture](./async-architecture) |

**Done when** you have a diagram and a filled checklist. **Read**: [Core components](./core-components), [What a harness is](./what-is-a-harness).

### 3. Query engine (the core loop)

The loop that calls the model, executes tool calls, appends results, and stops. Include step, token, and time budgets, error handling for malformed tool calls, and streaming if you have a UI.

**Done when** one scenario from your PRD runs end to end from the command line with a fake LLM in tests. **Reuse**: [`02-tool-calling-loop`](/projects/02-tool-calling-loop), [`03-react-agent`](/projects/03-react-agent). **Read**: [The agent loop and ReAct](./agent-loop-react), [Fault tolerance](./fault-tolerance).

### 4. Tools and skills

Design a small set of well-named tools with strict schemas and actionable errors. Package procedural know-how as skills that load on demand rather than living in the system prompt. Consider exposing tools via MCP so other clients can reuse them.

**Done when** every tool has a schema, a docstring the model can act on, and a unit test. **Reuse**: [`05-mcp-server`](/projects/05-mcp-server). **Read**: [Tool calling](./tool-calling), [Writing tools](./tool-design), [MCP](./mcp), [Skills](./skills).

### 5. Knowledge base

If your agent needs domain knowledge, add retrieval: chunking, embeddings, hybrid search, and citations back to sources. If it doesn't, say so in the PRD and skip this milestone.

**Done when** you have a retrieval eval (does the right chunk appear in the top k?) and the agent cites what it retrieved. **Reuse**: [`04-rag-pipeline`](/projects/04-rag-pipeline). **Read**: [RAG fundamentals](./rag-fundamentals), [Advanced retrieval](./advanced-retrieval), [Agentic RAG and memory](./agentic-rag-memory).

### 6. Context and memory

Decide what goes into each turn's context, how long sessions are compacted, and what (if anything) persists across sessions.

**Done when** a session longer than your context window still works, and cross-session memory (if any) can be inspected and deleted by the user. **Read**: [Context, state, and memory](./context-state-memory), [Context engineering](./context-engineering), [Context compaction](./context-compaction).

### 7. Permissions and sessions

Classify every tool as read-only, reversible, or irreversible. Gate the risky ones with approvals or a sandbox. Persist sessions so a run can be resumed, interrupted, and replayed.

**Done when** an irreversible action can't happen without approval, and a killed process can resume its session. **Reuse**: [`07-mini-coding-agent`](/projects/07-mini-coding-agent). **Read**: [Permissions and sandboxing](./permissions-sandboxing), [Sessions and interrupts](./sessions-interrupts), [Human-in-the-loop](./human-in-the-loop).

### 8. Hooks and commands

Add extension points: **hooks** that run your code before or after tool calls (policy checks, logging, formatting) and **commands** (slash commands or shortcuts) for common user intents.

**Done when** at least one hook enforces a rule that the prompt alone couldn't guarantee. **Read**: [Inside Claude Code](./inside-claude-code), [Inside Codex CLI](./inside-codex-cli), [Open-source harnesses](./open-source-harnesses).

### 9. Subagent orchestration

Only if your task benefits: delegate independent subtasks (search, review, test) to subagents with isolated context and clear output contracts.

**Done when** you can show, with your evals, that orchestration beats the single-agent version on quality or latency, at a cost you've measured. **Reuse**: [`05-langgraph-basics`](/projects/05-langgraph-basics), [`06-research-assistant`](/projects/06-research-assistant). **Read**: [Subagents](./subagents), [Orchestrator-workers and evaluator-optimizer](./orchestrator-evaluator), [Agent teams](./agent-teams), [LangGraph](./langgraph).

### 10. Evals

Turn your PRD scenarios into an eval suite: 20–50 realistic cases to start, with deterministic checks where possible and rubric-based LLM judges where not. Run it in CI and on every prompt change. Track cost and latency alongside success.

**Done when** you can report the success rate, cost, and latency from your PRD metrics, and a regression fails the build. **Reuse**: [`08-agent-evals`](/projects/08-agent-evals). **Read**: [Evaluating agents](./evaluating-agents), [Eval-driven development](./eval-driven-development).

### 11. Web UI, deployment, and demo

A simple web UI that streams the agent's steps and asks for approvals. Then deploy it somewhere others can try, with secrets in environment variables and tracing turned on. Finally, a 5-minute demo: the problem, a live run, one failure case and how you handle it, and your eval numbers.

**Done when** someone outside your team completes a task without your help. **Read**: [Observability](./observability), [Async architecture](./async-architecture).

## Capstone ideas

| Idea | Difficulty | Core milestones | Notes |
|---|---|---|---|
| **Docs Q&A agent** for an open-source project | ★☆☆ | 3, 4, 5, 10 | Clear success signal (answer + citation); good first capstone |
| **Personal research assistant** producing cited briefs | ★★☆ | 3, 4, 6, 9, 10 | Extends `06-research-assistant`; see [Deep research agents](./deep-research) |
| **Repo doctor**: diagnose and fix failing tests in a repo | ★★☆ | 3, 4, 7, 8, 10 | Tests give a verifiable outcome; needs a sandbox |
| **Data analyst agent** over a CSV/SQL dataset | ★★☆ | 3, 4, 7, 10 | Read-only SQL plus a Python sandbox; check answers against ground truth |
| **Support triage agent** with a mock ticketing system | ★★★ | All, especially 7, 9 | Side effects, approvals, memory of customer history |
| **Voice or browser assistant** for a narrow task | ★★★ | 3, 4, 7, 10, 11 | Latency and safety are the hard parts; see [Multimodal and real-time agents](./multimodal-realtime) |

Pick an idea where you can tell **automatically** whether the agent succeeded. That one property makes milestones 10 and 11 far easier.

## Grading rubric

Use this for self-review or peer review. Score each row 0–3.

| Criterion | 0 | 3 |
|---|---|---|
| **Problem and PRD** | Vague problem, no metrics | Concrete users, scenarios, and measurable targets |
| **Architecture fit** | Agentic everywhere by default | Agentic only where needed; trust boundaries explicit |
| **Core loop and tools** | Fragile; crashes on bad tool calls | Budgets, clear tool contracts, graceful errors |
| **Context, memory, knowledge** | Context grows until it fails | Deliberate context design; retrieval and memory measured |
| **Safety and permissions** | Any tool can do anything | Least privilege, approvals for irreversible actions, injection considered |
| **Evals** | A few manual runs | Automated suite in CI with success, cost, and latency |
| **Observability** | `print` statements | Traces per run; failures can be replayed |
| **Product and demo** | Works only on the author's machine | Deployed, usable by others, honest about limitations |
| **Code quality** | Untested, unreadable | Tests pass without an API key; readable; documented README |

A score of 18 or more out of 27 is a solid capstone. The **Evals** and **Safety** rows matter most: a project that scores 0 on either isn't production-ready, whatever the other rows say.

## Reusing the stage projects

| Stage project | Use it for |
|---|---|
| [`02-tool-calling-loop`](/projects/02-tool-calling-loop) | Starting point for the query engine and tool schemas |
| [`03-react-agent`](/projects/03-react-agent) | Loop structure, stop conditions, the fake LLM for tests |
| [`04-rag-pipeline`](/projects/04-rag-pipeline) | Knowledge base and retrieval eval |
| [`05-mcp-server`](/projects/05-mcp-server) | Exposing your tools over MCP |
| [`05-langgraph-basics`](/projects/05-langgraph-basics) | If you choose a graph framework for orchestration |
| [`06-research-assistant`](/projects/06-research-assistant) | Orchestrator-workers and evaluator patterns |
| [`07-mini-coding-agent`](/projects/07-mini-coding-agent) | Permissions, sessions, resume, interrupts |
| [`08-agent-evals`](/projects/08-agent-evals) | Eval harness, LLM-as-judge, regression checks |

Copy code across rather than importing between projects. Each project stays standalone, as the repo conventions require.

## Common misconceptions

::: warning "Do all 11 milestones at full depth"
The milestones are a checklist, not a quota. A capstone that does five milestones well and explains why it skipped the rest is better than one that touches all eleven superficially.
:::

::: warning "Evals come at the end"
If evals come last, you'll have no idea whether milestones 4–9 helped. Write the first cases as soon as the loop runs and grow the suite with every milestone.
:::

::: warning "Multi-agent makes it more impressive"
Reviewers are impressed by measured reliability, not by agent count. Add subagents only when your evals show they pay for their extra cost.
:::

## Discussion questions

- For your capstone idea, what is the automatic success signal? If there isn't one, how will you evaluate it?
- Which of your tools are irreversible, and what's the approval flow for each?
- What would you cut first if you had half the time?
- After the demo, what is the first failure you'd expect real users to hit?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Zero2Agent, [Agent Basic and Learning Map](https://onefly.top/zero2Agent/learn-agent-basic/index.html) (Chinese)
- This site: [Learning roadmap](/roadmap), [Articles by stage](./index)
