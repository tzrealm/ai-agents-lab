# What Is an Agent

> **TL;DR**: An agent is a system whose flow is directed by an LLM: the model calls tools in a loop, decides its own next step from environmental feedback, and keeps going until the goal is done or a stopping condition (such as a step limit) kicks in. The defining trait isn't the tools or the framework — it's that **the model controls the flow**.

## Background and motivation

A plain LLM call is one-shot: text in, text out. It can't check a fact, run code, or notice that its first attempt failed. Many real tasks — fixing a bug, researching a question, resolving a support ticket — need several steps whose number and order you can't know in advance. Agents exist to handle that kind of open-ended work.

## Core concepts

### A working definition

Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) defines agents as systems where LLMs **dynamically direct their own processes and tool usage**, keeping control over how they accomplish a task. In practice an agent is usually just:

> an LLM, using tools, in a loop, based on feedback from its environment.

Simon Willison's [shorter version](https://simonwillison.net/2025/Sep/18/agents/) says the same: an LLM agent *runs tools in a loop to achieve a goal*. "To achieve a goal" implies the loop isn't infinite: it ends when the task is complete or when the harness enforces a stopping condition such as a maximum number of iterations.

### The agent loop

```mermaid
flowchart LR
    G[Goal] --> T[Think:<br/>decide next step]
    T --> A[Act:<br/>call a tool]
    A --> O[Observe:<br/>read the result]
    O --> T
    T -->|goal reached| D[Done]
```

Each turn, the model looks at everything so far (the goal, previous actions, tool results) and picks one of two things: call another tool, or stop and answer. This pattern of interleaving reasoning with actions was popularized by the ReAct paper ([Yao et al., 2022](https://arxiv.org/abs/2210.03629)).

### Not "agent or not", but "how much does the model decide?"

There is no sharp line between "an LLM app" and "an agent". A more useful question is: **how much of the process does the model decide, and how much does your code decide?** Going down the table below, the model takes over more and more:

| Level | What the model decides | Example |
|---|---|---|
| Single LLM call | Only the text of its answer | Summarize this email |
| LLM + one tool call | Whether to call a tool, and with what arguments | "What's the weather in Paris?" → weather API |
| Workflow | The content of each step; **your code** fixes the steps | Draft → translate → proofread pipeline |
| Agent | **Which steps to take, in what order, and when to stop** | "Find and fix the failing test" |

Think of it as a dial for how much the model is in charge (its autonomy). Turn it up only when the task needs it — see [Workflows vs Agents](./workflow-vs-agent).

### Where agents work well today

- **Coding agents** (e.g. Claude Code, OpenAI Codex CLI): the environment gives fast, objective feedback — code compiles or doesn't, tests pass or fail.
- **Research agents**: search, read, follow leads, synthesize.
- **Operations and support**: investigate an issue across several systems, then take a bounded action.

What these have in common: the path isn't known up front, and there's a clear signal for progress.

## Code example

The whole idea fits in a few lines. Below, `llm` and `tools` are placeholders; stage 2 builds a real version.

```python
def run_agent(goal, llm, tools, max_steps=10):
    messages = [{"role": "user", "content": goal}]
    for _ in range(max_steps):
        reply = llm(messages, tools=tools)       # model decides the next step
        messages.append(reply)
        if not reply.tool_calls:                 # no tool requested -> done
            return reply.text
        for call in reply.tool_calls:            # act, then observe
            result = tools[call.name](**call.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    raise RuntimeError("Step limit reached without finishing")
```

Notice that the loop itself is trivial. Everything hard — what goes into `messages`, how tools are designed, when to stop, what the agent is allowed to do — lives around it. That's what the rest of the roadmap is about.

## Common misconceptions

::: warning "An agent is a framework"
LangGraph, CrewAI, and friends are tools for *building* agents. The agent is the loop and the decisions the model makes; you can write one in plain Python.
:::

::: warning "More autonomy is always better"
Autonomy costs predictability, latency, and money. If you can write the steps down, a workflow is usually the better choice.
:::

::: warning "A chatbot with a persona is an agent"
A chatbot that only talks back isn't directing a process or acting on an environment. Tools plus a model-driven loop are what make it an agent.
:::

## Discussion questions

- Pick a task from your own work. Which row of that table would it fit, and why?
- Why do coding agents work better than, say, agents that book travel?
- In the code example, what could go wrong if `max_steps` were removed?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Simon Willison, [I think "agent" may finally have a widely enough agreed upon definition to be useful jargon now](https://simonwillison.net/2025/Sep/18/agents/), 2025
- Yao et al., *ReAct: Synergizing Reasoning and Acting in Language Models*, 2022. [arXiv:2210.03629](https://arxiv.org/abs/2210.03629)
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
- Zero2Agent, [什么是 Agent](https://onefly.top/zero2Agent/learn-agent-basic/01-what-is-an-agent/index.html) (Chinese)
