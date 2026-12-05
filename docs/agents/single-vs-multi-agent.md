# Single-Agent vs Multi-Agent

> **TL;DR**: Splitting work across several agents helps when the task has **parallelizable breadth**, when workers benefit from **clean, isolated contexts**, or when roles need different tools or prompts. It hurts when steps are tightly coupled: agents lose context, make **conflicting decisions**, and multiply **token cost**. Start with one agent and split only along seams where little context needs to cross.

## Background and motivation

Once a single agent works, the next idea is usually "add more agents": a planner, a researcher, a coder, a reviewer, each with its own persona. Frameworks make this easy, and diagrams of agents talking to each other look impressive.

Two well-known public write-ups from mid-2025 seem to disagree:

- Anthropic's [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) reports that a lead agent with parallel subagents clearly beat a single agent on their internal research evaluation.
- Cognition's [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents) argues that most multi-agent architectures are fragile and that a single-threaded agent should be the default.

Read closely, they agree more than they disagree. Both say the answer depends on **how much context the pieces of work need to share**. This article turns that into a decision you can make.

## Core concepts

### What "multi-agent" means here

A multi-agent system runs more than one LLM loop, each with its **own context window**, and coordinates them. The coordination can be:

- **Hierarchical**: a lead agent delegates to [subagents](./subagents) and merges what they return (orchestrator-workers).
- **Peer-to-peer**: agents pass control or messages to each other ([agent teams, handoffs](./agent-teams)).

A single agent that calls many tools is still one agent. So is a [workflow](./workflow-vs-agent) that calls the LLM several times with fixed code in between.

```mermaid
flowchart LR
    subgraph S[Single agent]
        direction TB
        L1[LLM loop] <--> T1[Tools]
    end
    subgraph M[Multi-agent]
        direction TB
        Lead[Lead agent] --> W1[Worker 1]
        Lead --> W2[Worker 2]
        Lead --> W3[Worker 3]
        W1 --> Lead
        W2 --> Lead
        W3 --> Lead
    end
```

### When splitting helps

| Reason | Why it helps | Example |
|---|---|---|
| **Parallelizable breadth** | Independent subtasks run at the same time, so wall-clock time drops and more ground is covered | Researching ten companies; surveying several sub-topics |
| **Context isolation** | Each worker sees only its subtask, so the noise (raw pages, logs, failed attempts) never reaches the lead | A search subagent reads 20 pages and returns a 10-line summary |
| **Specialization** | Different prompts, tools, permissions, or even models per role | A read-only reviewer; a cheap model for bulk summarization |
| **Fresh eyes** | A reviewer that has not seen the author's reasoning judges the output on its merits | A critic in an [evaluator-optimizer](./orchestrator-evaluator) loop |

Anthropic's research system post is the strongest public evidence for the first two. Their lead agent (Claude Opus 4) with Claude Sonnet 4 subagents outperformed a single-agent Claude Opus 4 by **90.2%** on their internal research eval. They also found that in their BrowseComp analysis, **token usage alone explained 80% of the performance variance** — multi-agent helps largely because it lets the system spend more tokens in parallel, in separate context windows.

### When splitting hurts

| Cost | What goes wrong |
|---|---|
| **Lost context** | A worker only knows what its task description says. Missing goals, constraints, or earlier decisions lead to answers to a slightly different question |
| **Conflicting actions** | Parallel agents make implicit choices (style, naming, assumptions) that don't fit together |
| **Coordination overhead** | Planning, writing task descriptions, merging, and resolving conflicts are all extra LLM calls and extra failure points |
| **Token cost** | Each agent has its own system prompt, history, and tool results |
| **Harder debugging** | Failures are spread across several transcripts; the bug may be in a hand-off, not in any one agent |

Cognition's post states two principles: *"Share context, and share full agent traces, not just individual messages"* and *"Actions carry implicit decisions, and conflicting decisions carry bad results."* Their example: a "Flappy Bird clone" split into "background" and "bird" subtasks yields a background in the wrong visual style and a bird that doesn't match it, leaving the final agent to reconcile two incompatible pieces.

The cost side is quantified in Anthropic's post too: agents typically use about **4×** the tokens of a chat interaction, and their multi-agent system about **15×**. They also list where multi-agent is a poor fit: domains where all agents need the same context or have many dependencies, and most coding tasks, which have fewer truly parallelizable subtasks than research.

### Reconciling the two views

The key variable is **how much context must cross the boundary between agents**, and whether agents **write** to shared state.

```mermaid
flowchart TD
    Q[New task] --> A{Subtasks<br/>independent?}
    A -->|No| S[Single agent]
    A -->|Yes| B{Workers write<br/>shared state?}
    B -->|Yes| C["Single writer +<br/>read-only helpers"]
    B -->|No| D{Value worth<br/>extra tokens?}
    D -->|No| S
    D -->|Yes| M["Orchestrator +<br/>parallel workers"]
```

Research is read-heavy and broad: many independent searches, one synthesis at the end. Coding is write-heavy and tightly coupled: every edit constrains the next. That is why the research post found multi-agent compelling while the coding-focused post warned against it.

Cognition's own April 2026 follow-up, [Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working), lands in the same place: setups where extra agents contribute **analysis and review** while **writes stay single-threaded** (a clean-context code reviewer, escalating to a stronger model as a tool, a manager delegating bounded subtasks) work; unstructured swarms of parallel writers mostly don't.

### A practical checklist

Before adding a second agent, ask:

1. **Can one agent with better tools or [context engineering](./context-engineering) do it?** Try that first.
2. **Where is the seam?** Name the subtasks and what each needs to know. If you can't write each worker's task description without pasting the whole history, the seam is wrong.
3. **Who writes?** Prefer one writer. Helpers read, search, analyze, and review.
4. **What comes back?** Define the return format (condensed notes, a verdict, a diff), not "whatever the worker says".
5. **Is it worth it?** Estimate the token multiplier against the value of a better answer.
6. **Can you evaluate both?** Run the same eval set on the single-agent and multi-agent version. Keep the split only if it measurably wins.

## Code example

The smallest useful split: a lead that fans out independent questions to workers with fresh contexts and merges their short answers. Note the worker gets a complete task description and nothing else.

```python
from concurrent.futures import ThreadPoolExecutor

def worker(llm, subtask: str) -> str:
    # Fresh context: only this subtask, plus an explicit return format.
    messages = [{"role": "user", "content":
        f"Task: {subtask}\nReturn at most 5 bullet points with sources."}]
    return llm.run_agent_loop(system="You are a research worker.", messages=messages)

def lead(llm, question: str, subtasks: list[str]) -> str:
    with ThreadPoolExecutor(max_workers=4) as pool:
        notes = list(pool.map(lambda st: worker(llm, st), subtasks))
    merged = "\n\n".join(f"## {st}\n{n}" for st, n in zip(subtasks, notes))
    return llm.complete(f"Question: {question}\nFindings:\n{merged}\nWrite the answer.")
```

A full, tested version — with dynamic planning, a search tool, an evaluator loop, and human approval — is the stage project [`06-research-assistant`](/projects/06-research-assistant).

## Common misconceptions

::: warning "More agents means more intelligence"
Extra agents add capacity (more tokens, more parallel searches), not judgment. If the task needs one coherent line of reasoning, splitting it fragments that reasoning.
:::

::: warning "Give each agent a persona and they'll collaborate like a team"
Role names ("You are the architect") don't create shared understanding. Agents only share what you explicitly pass between them.
:::

::: warning "Multi-agent is cheaper because workers use smaller models"
Cheaper workers can lower the per-token price, but total tokens usually go up a lot. Measure the whole system, not one call.
:::

::: warning "If it works for research, it works for coding"
The same architecture behaves very differently when agents write to shared state. Parallel writers need ownership boundaries and isolation, or they overwrite each other.
:::

## Discussion questions

- Take a task you've automated. Where is the natural seam, and how much context would have to cross it?
- What would you put in a worker's task description so it can't drift into a sibling's subtask?
- How would you design an eval that fairly compares a single agent with a multi-agent version at equal token budgets?
- When is "a single writer with read-only helpers" not enough?

## References

- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) (June 2025)
- Walden Yan (Cognition), [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents) (June 2025)
- Walden Yan (Cognition), [Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working) (April 2026)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
