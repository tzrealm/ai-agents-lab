# AI Agent Learning Roadmap

> **TL;DR**: Agent = LLM + Context + Tools. Learn the core loop first, then context and memory, then the tool ecosystem and frameworks, then multi-agent systems, then dissect real coding-agent harnesses, and finally make it production-ready. Advanced topics and a capstone project come last.

::: info About this roadmap
Compiled in December 2026 from public roadmaps, courses, and curricula — most notably [Zero2Agent](https://onefly.top/zero2Agent/learn-agent-basic/index.html), Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), the [Hugging Face Agents Course](https://huggingface.co/learn/agents-course), and [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) (see [References](#references)). Durations are rough guides.
:::

## Prerequisites

You **don't** need a machine learning background (gradient descent, Transformer internals) to build agents. You need:

- Comfortable writing Python (or TypeScript) and calling HTTP APIs
- Hands-on experience with tools like ChatGPT, Claude, or Cursor
- A rough idea of what tokens and context windows are — stage 2 fills in the rest

## Overview

```mermaid
flowchart TD
    S1[1. Core concepts] --> S2[2. LLM APIs & tool calling]
    S2 --> S3[3. Single agent: loop, context, memory]
    S3 --> S4[4. RAG & knowledge]
    S3 --> S5[5. Tool ecosystem & frameworks]
    S4 --> S6[6. Multi-agent & design patterns]
    S5 --> S6
    S6 --> S7[7. Coding agents & harness internals]
    S7 --> S8[8. Production: evals, security, infra]
    S8 --> S9[9. Advanced topics - optional]
    S8 --> C[Capstone project]
```

| Stage | Theme | Hands-on project | Rough duration |
|---|---|---|---|
| 1 | Core concepts | — | 1 week |
| 2 | LLM APIs & tool calling | [`02-tool-calling-loop`](/projects/02-tool-calling-loop) | 1–2 weeks |
| 3 | Single agent: loop, context, memory | [`03-react-agent`](/projects/03-react-agent) | 2–3 weeks |
| 4 | RAG & knowledge | [`04-rag-pipeline`](/projects/04-rag-pipeline) | 2 weeks |
| 5 | Tool ecosystem & frameworks | [`05-mcp-server`](/projects/05-mcp-server), [`05-langgraph-basics`](/projects/05-langgraph-basics) | 3 weeks |
| 6 | Multi-agent & design patterns | [`06-research-assistant`](/projects/06-research-assistant) | 2–3 weeks |
| 7 | Coding agents & harness internals | [`07-mini-coding-agent`](/projects/07-mini-coding-agent) | 3–4 weeks |
| 8 | Production: evals, security, infra | [`08-agent-evals`](/projects/08-agent-evals) | 2–3 weeks |
| 9 | Advanced topics (optional) | pick one | ongoing |
| ★ | Capstone | `capstone-*` | 4+ weeks |

## Stage 1 · Core concepts

Build a correct mental model before writing code.

- What an agent is: an LLM in a loop that decides its own next action, until the goal is reached
- **Workflow vs agent**: predefined code paths vs model-directed control flow — and when each is the right choice
- The core components: model, context (instructions, history, retrieved data), tools, state, and the control loop — *Agent = LLM + Context + Tools*
- Why agent demos break in production: compounding errors, unbounded loops, context drift, fragile tool contracts
- When **not** to build an agent

## Stage 2 · LLM APIs & tool calling

The building blocks every agent is made of.

- Messages APIs: roles, system prompts, multi-turn conversations, token limits, sampling parameters
- **Structured output**: JSON schemas and typed responses
- **Tool calling** end to end: tool definitions → the model's tool-call request → executing it → returning the result → the model continues
- Streaming events, parallel tool calls, matching tool results to their calls
- Prompt engineering for tools: writing tool names, descriptions, and parameter docs the model can actually use
- SDKs compared: Anthropic SDK (Messages API + tool use), OpenAI Agents SDK (agents, tools, handoffs), Google genai SDK

**Project — [`02-tool-calling-loop`](/projects/02-tool-calling-loop)**: a complete tool-calling loop with a deterministic fake LLM provider (no API key needed for tests), plus an optional real provider.

## Stage 3 · Single agent: loop, context, memory

- **The agent loop / ReAct**: reason → act → observe → repeat; stop conditions and iteration limits
- **Context, state, and memory**: what goes into the context window each turn, what persists across turns, what persists across sessions
- **Context engineering**: designing model input systematically — instructions, tool results, retrieved knowledge, and what to leave out
- **Context compaction**: summarizing and trimming history to sustain long sessions
- **Planning**: explicit task lists (e.g. a todo tool) so the agent doesn't lose its way
- **Reflection** and self-correction
- **Loop engineering**: letting an agent iterate against feedback (tests, linters, validators) until the result is correct
- Error handling: tool failures, retries, and recovery

**Project — [`03-react-agent`](/projects/03-react-agent)**: a ReAct agent from scratch in pure Python, with a todo-list planner, short-term memory, and context compaction.

## Stage 4 · RAG & knowledge

- What RAG solves (and what planning and reflection solve instead)
- The basic pipeline: chunking → embeddings → vector search → reranking → generation with citations
- Advanced retrieval: hybrid search (keyword + vector), contextual retrieval, GraphRAG
- Agentic RAG: letting the agent decide when and what to retrieve
- Memory architectures: episodic vs semantic memory, long-term memory stores

**Project — [`04-rag-pipeline`](/projects/04-rag-pipeline)**: retrieval over this wiki's own docs, then upgraded to agentic retrieval.

## Stage 5 · Tool ecosystem & frameworks

- **MCP (Model Context Protocol)**: servers, clients, tools, resources, prompts; transports; approval boundaries
- **Skills**: loading domain knowledge and instructions on demand instead of stuffing the context
- **LangGraph** in depth: State, Node, Graph; sequential graphs; conditional edges; parallel fan-out / fan-in; prompt chaining; checkpoints
- Framework survey — know what exists and why, go deep on **one**:

| Framework | Language | Positioning |
|---|---|---|
| LangChain / LangGraph | Python, TS | The most widely used; LangGraph for stateful graphs |
| OpenAI Agents SDK | Python, TS | Lightweight agents, tools, and handoffs |
| Claude Agent SDK | Python, TS | The harness behind Claude Code, as a library |
| Google ADK | Python, Java | Google's official agent development kit |
| AutoGen / Microsoft Agent Framework | Python, .NET | Multi-agent conversations |
| Semantic Kernel | C#, Python, Java | Microsoft's enterprise AI SDK |
| CrewAI | Python | Role-based multi-agent crews |
| smolagents | Python | Minimal, code-writing agents |
| Mastra | TypeScript | TypeScript-native agent framework |
| Vercel AI SDK | TypeScript | Full-stack AI apps |
| AgentScope | Python | Alibaba's multi-agent framework |
| Eino | Go | ByteDance's Go agent framework |

- Framework vs no framework: what you gain, what you give up

**Projects — [`05-mcp-server`](/projects/05-mcp-server)** (an MCP server exposing a few useful tools) **and [`05-langgraph-basics`](/projects/05-langgraph-basics)** (the stage 3 agent rebuilt as a LangGraph graph).

## Stage 6 · Multi-agent & design patterns

- The boundary between single-agent and multi-agent: when splitting actually helps
- Workflow patterns: prompt chaining, routing, parallelization
- **Orchestrator-workers** and **evaluator-optimizer**
- **Subagents** for context isolation: delegating so the main agent's context stays clean
- Handoffs between agents
- Agent teams: shared task boards, structured communication protocols, self-organizing teams
- Isolation for parallel agents (e.g. one git worktree per agent)
- Human-in-the-loop: approvals and interrupts

**Project — [`06-research-assistant`](/projects/06-research-assistant)**: an orchestrator that plans, dispatches research subagents in parallel, and merges results through an evaluator.

## Stage 7 · Coding agents & harness internals

Coding agents are the most successful real-world agents so far. Taking one apart teaches you production agent design.

- What a **harness** is: the runtime around the model — loop, tools, permissions, sessions, extensions
- Case studies — compare how real harnesses solve the same problems:
  - **Claude Code**: agent loop, tool use, todo planning, subagents, skills, context compaction, task system, background tasks, agent teams, worktree isolation, hooks
  - **OpenAI Codex CLI**: layered config, approval policies, platform-native sandboxing, MCP integration, SDK
  - Other open-source harnesses (e.g. Pi, OpenClaw, DeepSeek Harness): provider adapters, plugin/extension systems, event streams
- Cross-cutting design topics:
  - Tool pipelines: why a capability isn't the same as a permission
  - Permissions and approval modes; sandboxing and system isolation
  - Session logs as the source of truth; resuming and branching sessions
  - Handling user interrupts mid-task
  - Runtime surfaces: one runtime serving CLI, IDE, and web
- Using coding agents well in daily development

**Project — [`07-mini-coding-agent`](/projects/07-mini-coding-agent)**: a minimal coding agent with file and shell tools, a permission gate, a session log, and context compaction.

## Stage 8 · Production: evals, security, infra

- **Evaluation**: building eval sets, task success metrics, LLM-as-judge, regression testing
- **Eval-driven development**: let evals drive prompt, tool, and workflow changes
- Observability: tracing, cost and latency monitoring
- **Security**: prompt injection, putting trust boundaries outside the model, least-privilege tools, sandboxing, secrets handling
- Fault tolerance: timeouts, retries, idempotent tools, fallbacks
- Agent infrastructure: from harness to production — async and event-driven architectures, queues, long-running tasks, deployment

**Project — [`08-agent-evals`](/projects/08-agent-evals)**: an eval harness for a small agent under test: a YAML eval set, outcome/trajectory/LLM-judge graders, pass@k and pass^k, JSONL tracing, and a CI regression gate.

## Stage 9 · Advanced topics (optional)

Pick what's relevant to you:

- **Multimodal and real-time agents**: vision, voice agents, computer use
- **Agent self-evolution**: improving without changing weights — accumulated skills, memories, and prompt refinement
- **Agent training**: SFT on agent trajectories (loss masking), RL for agents (PPO vs GRPO), data mixing, training environments and sandboxes, from training to deployment
- **Deep research agents**

## Capstone project

Bring everything together in one end-to-end agent product. Suggested milestones:

1. PRD: problem, users, success metrics
2. System architecture
3. Query engine (the core loop)
4. Tools and skills
5. Knowledge base
6. Context and memory
7. Permissions and sessions
8. Hooks and commands
9. Subagent orchestration
10. Evals
11. Web UI, deployment, and demo

## Core design patterns

From Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents):

| Pattern | Idea | When to use |
|---|---|---|
| Prompt chaining | Split a task into fixed sequential steps | The task decomposes cleanly into steps |
| Routing | Classify the input, then send it to a specialized handler | Distinct categories of input need different handling |
| Parallelization | Run fixed subtasks concurrently, or run the same task several times and vote | Subtasks are independent, or you want more confidence |
| Orchestrator-workers | A central model breaks down the task dynamically and delegates to workers | Subtasks can't be known in advance |
| Evaluator-optimizer | One call generates, another critiques, in a loop | Clear evaluation criteria exist and iteration measurably helps |

::: tip Start simple
A single well-prompted LLM call with tools is often enough. Move to workflows, and then to autonomous agents, only when the simpler option clearly falls short.
:::

## Recommended resources

| Resource | Notes |
|---|---|
| [Anthropic — Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) | The classic design-pattern article — **read this first** |
| [Zero2Agent](https://onefly.top/zero2Agent/learn-agent-basic/index.html) | Chinese curriculum, 13 modules: fundamentals, LangGraph, SDKs, framework survey, harness deep dives (Claude Code, Codex CLI, Pi, DeepSeek Harness), training, and a final project |
| [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course) | smolagents, LlamaIndex, LangGraph; free certificates |
| [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) | Standalone lessons with runnable code and many translations |
| DeepLearning.AI — *Agentic AI*, *AI Agents in LangGraph* | Free to audit; certificates are paid |
| Anthropic Academy (MCP courses) | Free; about 90 minutes to get started with MCP |

## Discussion questions

- When is a fixed workflow better than an autonomous agent?
- What belongs in the context window, and what should be retrieved on demand?
- Why shouldn't a tool's capability double as its permission?
- What's the minimum you'd need to evaluate and monitor before letting an agent act on real systems?

## References

- Zero2Agent, [Agent Basic and Learning Map](https://onefly.top/zero2Agent/learn-agent-basic/index.html) (Chinese)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course)
- Microsoft, [AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners)
- [How to Learn AI Agents in 2026: A Step-by-Step Roadmap](https://aqsazafar81.substack.com/p/how-to-learn-ai-agents-in-2026-a)
- [How to Learn Agentic AI in 2026: The 6-Stage Roadmap](https://rockybhatia.substack.com/p/how-to-learn-agentic-ai-in-2026-the)
- [Agentic AI Self-Study Roadmap 2026 — Scaler](https://www.scaler.com/blog/agentic-ai-roadmap/)
- [ForceInjection/AI-fundamentals — 2026 agent learning roadmap](https://github.com/ForceInjection/AI-fundamentals/blob/main/08_agentic_system/agent_course_hub/2026-agent-learning-roadmap-blog.md) (Chinese)
