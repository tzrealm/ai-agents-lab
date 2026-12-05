# Core Components of an Agent

> **TL;DR**: Agent = LLM + Context + Tools — run by a control loop that manages state. The model decides; the context is everything it can see; tools are how it acts; the loop (the **harness**) decides what it's allowed to do and when it stops.

## Background and motivation

When an agent misbehaves, "the model is dumb" is rarely the whole story. Usually the cause is one specific component: missing context, a confusing tool, no stop condition. Knowing the parts lets you diagnose problems and know where each later roadmap stage fits.

## Core concepts

### The big picture

```mermaid
flowchart TB
    subgraph H[Harness / control loop]
        M[LLM]
        C[Context]
        S[State & memory]
    end
    U[User goal] --> C
    C --> M
    M -->|tool call| T[Tools]
    T -->|result| C
    T <--> E[Environment]
    S <--> C
    M -->|final answer| U
```

### The components

| Component | What it is | Questions it answers | Where we go deeper |
|---|---|---|---|
| **Model (LLM)** | The decision-maker | What should happen next? Is the goal reached? | Stage 2 |
| **Context** | Everything in the model's input this turn: system prompt, goal, history, tool results, retrieved knowledge | What does the model know right now? | Stage 3 (context engineering) |
| **Tools** | Functions the model can request: read data, take actions | What can the agent do and see? | Stages 2, 5 (MCP) |
| **State & memory** | What persists: within a turn, across turns, across sessions | What does it remember, and where is that stored? | Stages 3, 4 |
| **Control loop (harness)** | The code running the loop: executes tools, enforces limits and permissions, handles errors, decides when to stop | What is allowed, and when does it end? | Stages 3, 7, 8 |
| **Environment** | The world the tools touch: files, APIs, databases, a browser | Where do actions land, and what feedback comes back? | Throughout |

### Model

The model makes every decision: which tool, with what arguments, and whether it's done. Better models make better decisions, but the model only knows what's in its context and can only act through the tools you give it.

### Context

The context window is the agent's entire working world for a turn. Anything not in it doesn't exist for the model. It's also finite: as tool results pile up, older content has to be summarized or dropped. Deciding what goes in is **context engineering** (stage 3).

### Tools

A tool is a name, a description, and a parameter schema the model reads, plus code that runs when it's called. Two kinds:

- **Information tools**: search, read a file, query a database — safe to retry.
- **Action tools**: send an email, write a file, issue a refund — have side effects, need more care.

The model picks tools by reading their names and descriptions, so writing tools is closer to writing documentation than writing code.

### State and memory

- **In-context (short-term)**: the conversation history in the current context window.
- **External (long-term)**: notes, files, vector stores, databases the agent reads and writes through tools.

Lilian Weng's [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/) frames an agent's capabilities as **planning, memory, and tool use** — a useful complement to the structural view above.

### Control loop (the harness)

The loop from [What Is an Agent](./what-is-an-agent) looks trivial, but in production it carries a lot of responsibility:

- stop conditions and step, time, and cost budgets
- permission checks before risky tools run
- turning tool errors into useful feedback rather than crashes
- logging every step so runs can be replayed and evaluated

Stage 7 takes real harnesses like Claude Code apart to see how they do this.

## Code example

Mapping the components onto code:

```python
SYSTEM = "You are a support agent. Use tools to look things up; never guess order details."  # context

tools = {                                   # tools (information + action)
    "get_order": get_order,
    "issue_refund": issue_refund,
}
REQUIRES_APPROVAL = {"issue_refund"}        # harness policy

def run(goal, llm, max_steps=8):            # harness / control loop
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": goal}]          # state (in-context)
    for _ in range(max_steps):
        reply = llm(messages, tools=tools)                  # model
        messages.append(reply)
        if not reply.tool_calls:
            return reply.text
        for call in reply.tool_calls:
            if call.name in REQUIRES_APPROVAL and not ask_human(call):
                result = "Denied by user."
            else:
                result = tools[call.name](**call.arguments)  # environment
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    return "Stopped: step limit reached."
```

## Common misconceptions

::: warning "The model is the agent"
The same model can be an excellent or a terrible agent depending on its context, tools, and harness. Much of agent quality is engineering around the model.
:::

::: warning "A bigger context window solves memory"
Bigger windows help, but cost, latency, and the model's attention over very long inputs still limit you. You still need to decide what goes in.
:::

## Discussion questions

- For an agent you've used, which component would you improve first, and why?
- Which of your tools would be "action tools", and what guardrails would they need?
- What should be in the context on turn 1 vs turn 20?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) — see "the augmented LLM"
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
- Zero2Agent, [一个 Agent 系统的核心组成](https://onefly.top/zero2Agent/learn-agent-basic/03-core-components/index.html) (Chinese)
