# Workflows vs Agents

> **TL;DR**: In a **workflow**, your code decides the steps and the LLM fills them in. In an **agent**, the LLM decides the steps. Workflows are predictable and cheap; agents are flexible and expensive. Choose the least autonomous design that solves the problem.

## Background and motivation

"Agent" is often used for anything built with an LLM. That hides the most important design decision you'll make: **who controls the flow — your code or the model?** Getting this wrong is a common reason LLM projects become slow, costly, or unreliable.

## Core concepts

### Definitions

Following Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents):

- **Workflows** are systems where LLMs and tools are orchestrated through **predefined code paths**.
- **Agents** are systems where LLMs **dynamically direct their own processes and tool usage**.

Both fall under the umbrella of "agentic systems".

### Side by side

```mermaid
flowchart LR
    subgraph W[Workflow: code decides]
        direction LR
        W1[Classify] --> W2[Draft reply] --> W3[Check tone] --> W4[Send]
    end
```

```mermaid
flowchart LR
    subgraph A[Agent: model decides]
        direction LR
        A1[LLM] -->|tool call| A2[Tools]
        A2 -->|result| A1
        A1 -->|done| A3[Answer]
    end
```

| | Workflow | Agent |
|---|---|---|
| Who picks the next step | Your code | The model |
| Number of steps | Fixed, or a few known branches | Unknown in advance |
| Predictability | High — same path every time | Lower — paths vary run to run |
| Cost and latency | Bounded and easy to estimate | Variable, can grow quickly |
| Debugging | Inspect each fixed step | Read the trajectory to see what it decided |
| Handles the unexpected | Poorly — only paths you coded | Well — can adapt and retry |
| Typical failure | Rigid: breaks on unforeseen input | Drifts: loops, wanders off, over-acts |

### How to choose

Ask these in order:

1. **Can one well-prompted LLM call (maybe with retrieval) do it?** Then stop there.
2. **Can you write the steps down in advance?** Use a workflow.
3. **Is the path genuinely open-ended**, is there a reliable signal of progress (tests, validators, search results), and is the cost of a wrong action bounded (sandbox, approvals)? Then an agent makes sense.

If you answer "no" to the last part — no progress signal, or mistakes are expensive and irreversible — an agent is risky even if the task is open-ended.

### Hybrids are normal

Real systems mix both:

- **An agent inside a workflow step**: a fixed pipeline where one step ("investigate the root cause") is handed to an agent.
- **Workflows as agent tools**: an agent can call a deterministic workflow (e.g. "generate invoice") as a single tool.
- **Workflow with an agent fallback**: route common cases through fixed paths; send only the unusual ones to an agent.

## Example: a customer support ticket

- **Workflow**: classify the ticket → retrieve the matching help article → draft a reply → check tone → send. Five steps, every time. Works great for "how do I reset my password?".
- **Agent**: "My order shows delivered but I never got it." The model looks up the order, checks the carrier's tracking, notices a wrong address, checks the refund policy, and decides between a reship and a refund. You couldn't have hard-coded that path.

A good design uses the workflow by default and escalates to the agent only when classification says the case is unusual.

## Common misconceptions

::: warning "Workflows are the old way; agents replace them"
Workflows are often the *right* answer. Most production LLM systems are workflows, possibly with an agentic step.
:::

::: warning "If I use an agent framework, I'm building an agent"
Many framework graphs are workflows: the code defines the edges. What matters is who decides the next step at runtime.
:::

## Discussion questions

- Take a workflow you know. Which step, if any, would benefit from being agentic?
- What progress signal would an agent in your domain rely on? Is it trustworthy?
- How would you cap the cost of an agent whose number of steps is unknown?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Zero2Agent, [Workflow 和 Agent 的区别](https://onefly.top/zero2Agent/learn-agent-basic/02-workflow-vs-agent/index.html) (Chinese)
