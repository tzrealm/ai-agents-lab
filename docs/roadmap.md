# AI Agent Learning Roadmap

> **TL;DR**: Most 2026 roadmaps share the same arc — fundamentals → a single agent → one framework learned deeply → multi-agent patterns → evaluation and production. Start with the simplest thing that works and add complexity only when you need it.

::: info About this roadmap
Compiled in December 2026 from public roadmaps, course pages, and articles (see [References](#references)). There is no single authoritative curriculum, and most sources are blogs, so treat the durations as rough guides. Course content, certificates, and pricing change often — check the official pages before enrolling.
:::

## Overview

```mermaid
flowchart LR
    S0[0. Foundations] --> S1[1. LLM app basics]
    S1 --> S2[2. Single agent]
    S2 --> S3[3. Frameworks & MCP]
    S3 --> S4[4. Multi-agent & patterns]
    S4 --> S5[5. Production / AgentOps]
```

Total time estimates vary widely: from a 12-week plan to 4–6 months, and 8–12 months for roadmaps that start from Python and machine learning basics.

## Stages

| Stage | What to learn | Hands-on | Rough duration |
|---|---|---|---|
| **0. Foundations** | Python, HTTP APIs, JSON, async; LLM basics (tokens, context window, temperature) | Call an LLM API with an SDK | 1–2 weeks (skip if you already code) |
| **1. LLM app basics** | Prompt engineering, structured output, **tool use / function calling**, retrieval-augmented generation (RAG) | A Q&A bot over your own documents | 2–4 weeks |
| **2. Single agent** | The **ReAct** loop (reason + act), planning, short- and long-term memory, error recovery | Hand-write an agent loop without a framework | 2–3 weeks |
| **3. Frameworks & protocols** | Learn **one** framework deeply: LangGraph (stateful workflows), CrewAI (role-based collaboration), AutoGen / Microsoft Agent Framework (agent conversations), or smolagents. Learn **MCP (Model Context Protocol)**, which is becoming the standard tool interface | Rebuild the stage 2 agent with a framework and connect an MCP server | 3–4 weeks |
| **4. Multi-agent & patterns** | Prompt chaining, routing, parallelization, **orchestrator-workers**, **evaluator-optimizer**, human-in-the-loop | A research assistant: one orchestrator plus specialist sub-agents | 3–4 weeks |
| **5. Production (AgentOps)** | Evals, tracing, cost and latency monitoring, permissions and safety (e.g. prompt injection), deployment | Add an eval set and tracing to the stage 4 project | Ongoing |

## Core design patterns

These come from Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), the most widely referenced write-up on the topic:

| Pattern | Idea | When to use |
|---|---|---|
| Prompt chaining | Split a task into fixed sequential steps | The task decomposes cleanly into steps |
| Routing | Classify the input, then send it to a specialized handler | Distinct categories of input need different handling |
| Parallelization | Run fixed subtasks concurrently, or run the same task several times and vote | Subtasks are independent, or you want more confidence |
| Orchestrator-workers | A central model breaks down the task dynamically and delegates to workers | Subtasks can't be known in advance |
| Evaluator-optimizer | One call generates, another critiques, in a loop | Clear evaluation criteria exist and iteration measurably helps |

::: tip Start simple
The common advice: a single well-prompted LLM call with tools is often enough. Move to workflows, and then to autonomous agents, only when the simpler option clearly falls short.
:::

## 2026 trends

- **From single tool calls to stateful orchestration**: state machines, persistent state, and human approval at key steps.
- **Enterprise readiness**: permissions, tracing, cost monitoring, and evaluation are now the focus — can a team rely on the agent?
- **Standardized tool access**: MCP is widely adopted as the way agents connect to tools and data.

## Recommended resources

All free or free to audit.

| Resource | Notes |
|---|---|
| [Anthropic — Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) | The classic design-pattern article — **read this first**. The post notes the tooling landscape has changed a lot since December 2024 |
| [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course) | The most-cited starting point: smolagents, LlamaIndex, LangGraph, memory, multi-step reasoning, deployment. Free certificates, no deadline |
| [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) | Roughly ten standalone lessons with runnable Python and many translations (including Chinese); leans on Microsoft's stack |
| DeepLearning.AI — *Agentic AI* (Andrew Ng), *AI Agents in LangGraph* | Free to audit; certificates are paid. The LangGraph course takes 2–3 hours |
| Anthropic Academy (MCP courses) | Free; about 90 minutes to get started with MCP |

## How this maps to AI Agents Lab

Stage 0 lives in [Foundations](/foundations/); stages 1–5 live in [Building Agents](/agents/).

| Stage | Wiki article (planned) | Project (planned) |
|---|---|---|
| 0 | [Transformers and Attention](/foundations/transformer) | [`foundations-gradient-descent`](/projects/foundations-gradient-descent) ✅ |
| 1 | Tool use, RAG | `agents-rag-demo` |
| 2 | ReAct | `agents-react-from-scratch` — pure Python, no framework |
| 3 | MCP, frameworks | `agents-mcp-server`, `agents-langgraph-basics` |
| 4 | Design patterns | `agents-research-assistant` — orchestrator + sub-agents |
| 5 | Evals | an `evals/` folder for the projects above |

## Discussion questions

- When is a fixed workflow better than an autonomous agent?
- What's the minimum you'd need to monitor before letting an agent act on real systems?
- Which framework fits your use case, and what would you lose by not using one?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course)
- Microsoft, [AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) · [launch post](https://devblogs.microsoft.com/agent-framework/ai-agents-for-beginners-course-10-lessons-teaching-you-how-to-start-building-ai-agents/)
- [How to Learn AI Agents in 2026: A Step-by-Step Roadmap](https://aqsazafar81.substack.com/p/how-to-learn-ai-agents-in-2026-a)
- [How to Learn Agentic AI in 2026: The 6-Stage Roadmap](https://rockybhatia.substack.com/p/how-to-learn-agentic-ai-in-2026-the)
- [Agentic AI Self-Study Roadmap 2026 — Scaler](https://www.scaler.com/blog/agentic-ai-roadmap/)
- [Agentic AI Roadmap — upGrad](https://www.upgrad.com/blog/agentic-ai-roadmap/)
- [The AI Agents Roadmap Nobody Is Talking About (2026 Edition) — DEV](https://dev.to/cypriantinasheaarons/the-ai-agents-roadmap-nobody-is-talking-about-2026-edition-5774)
- [Best Courses to Learn AI Agents in 2026 — Scrimba](https://scrimba.com/articles/best-courses-to-learn-ai-agents-and-agentic-ai-in-2026)
- [ForceInjection/AI-fundamentals — 2026 agent learning roadmap](https://github.com/ForceInjection/AI-fundamentals/blob/main/08_agentic_system/agent_course_hub/2026-agent-learning-roadmap-blog.md) (Chinese)
