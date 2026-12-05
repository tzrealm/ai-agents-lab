# Framework Survey and How to Choose

> **TL;DR**: Agent frameworks package the same few ideas: a model abstraction, tools, the loop, state and memory, multi-agent coordination, persistence, and tracing. They differ in **language**, **how much control they give you** (low-level graphs vs high-level agents), **which model provider they favor**, and **what they're built for** (coding harness, multi-agent crews, full-stack web apps). Know the landscape, pick by your constraints, go deep on one, and be ready to drop down to plain code when the framework gets in the way.

## Background and motivation

By now you've built a tool-calling loop ([`02-tool-calling-loop`](/projects/02-tool-calling-loop)), a ReAct agent ([`03-react-agent`](/projects/03-react-agent)), and the same agent as a LangGraph graph ([`05-langgraph-basics`](/projects/05-langgraph-basics)). That's the best preparation for evaluating frameworks: you know which parts are hard and which are boilerplate, so you can tell what a framework actually saves you.

The landscape moves fast. Projects get renamed, merged, or archived. For example, Microsoft's AutoGen repository is now archived and points new users to Microsoft Agent Framework. The descriptions below come from each project's official repository or docs as of late 2026. Check the links before you commit to anything.

## Core concepts

### What a framework gives you

| Building block | What it means | You built it in |
|---|---|---|
| Model abstraction | One interface over several providers | Stage 2 (`LLMProvider`) |
| Tools | Schemas from functions, execution, error handling | Stage 2 |
| Agent loop | Call model → run tools → repeat → stop | Stage 3 |
| State and memory | History, compaction, long-term stores | Stage 3, 4 |
| Orchestration | Graphs, handoffs, parallel branches, subagents | Stage 5, 6 |
| Persistence and HITL | Checkpoints, pause/resume, approvals | Stage 5 (LangGraph) |
| Observability | Traces of every model and tool call | Stage 8 |
| Integrations | MCP, vector stores, hosted tools, UIs | Stage 4, 5 |

### The landscape

| Framework | Languages | Positioning (from the project's own description) | Good at |
|---|---|---|---|
| [LangChain](https://github.com/langchain-ai/langchain) / [LangGraph](https://github.com/langchain-ai/langgraph) | Python, TypeScript | LangChain: high-level agents and integrations. LangGraph: low-level stateful graphs | Custom control flow, persistence, interrupts, large integration ecosystem |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) | Python, TypeScript | "A lightweight, powerful framework for multi-agent workflows" | Few primitives: agents, tools, handoffs, guardrails, sessions, tracing. Voice and realtime agents. Provider-agnostic |
| [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) | Python, TypeScript | The Claude Code agent harness as a library (the Python package bundles the Claude Code CLI) | File, shell, and code tools out of the box, permissions, subagents, MCP. Strong for coding and ops agents |
| [Google ADK](https://github.com/google/adk-python) | Python, Java, Go, TypeScript (plus Kotlin) | "Code-first toolkit for building, evaluating, and deploying" agents. Optimized for Gemini but model-agnostic | Multi-agent hierarchies, a graph-based workflow runtime (ADK 2.0), built-in evaluation, Google Cloud deployment |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) | Python, .NET (Go in a separate repo) | Successor to AutoGen and Semantic Kernel, for "production-grade AI agents and multi-agent workflows" | Graph-based workflows (sequential, concurrent, handoff, group), checkpointing, HITL, OpenTelemetry, Azure integration |
| [AutoGen](https://github.com/microsoft/autogen) | Python, .NET | Multi-agent conversation framework. **Archived**, no longer maintained | Historical reference. Migrate to Microsoft Agent Framework |
| [Semantic Kernel](https://github.com/microsoft/semantic-kernel) | C#, Python, Java | Model-agnostic SDK for enterprise AI apps. Its README now points to Microsoft Agent Framework as the successor | Plugins, enterprise .NET and Java stacks, existing SK codebases |
| [CrewAI](https://github.com/crewAIInc/crewAI) | Python | "Role-playing, autonomous AI agents", with Crews (autonomy) and Flows (event-driven control) | Fast prototyping of role-based multi-agent teams |
| [smolagents](https://github.com/huggingface/smolagents) | Python | "A barebones library for agents that think in code" | `CodeAgent` writes its actions as Python code. Small core (~1,000 lines per its README), Hugging Face Hub integration |
| [Mastra](https://github.com/mastra-ai/mastra) | TypeScript | TypeScript framework for AI apps and agents | Agents, graph workflows with suspend/resume, memory, RAG, evals, observability, MCP servers, React/Next.js integration |
| [Vercel AI SDK](https://github.com/vercel/ai) | TypeScript | "Provider-agnostic TypeScript toolkit" for AI apps and agents | Unified model API, streaming UI hooks for React, Svelte, Vue, Angular. Full-stack web apps |
| [AgentScope](https://github.com/agentscope-ai/agentscope) | Python | Agent framework, originally from Alibaba's ModelScope team ([paper](https://arxiv.org/abs/2402.14034)). Now at version 2.0 | Multi-agent apps, realtime voice agents, pipelines |
| [Eino](https://github.com/cloudwego/eino) | Go | LLM app framework from ByteDance's CloudWeGo. Draws on LangChain and Google ADK, follows Go conventions | Go services: components, graph composition, an agent development kit with interrupt/resume |

### A rough map

```mermaid
quadrantChart
    title Control vs abstraction
    x-axis Low-level control --> High-level agents
    y-axis General purpose --> Opinionated runtime
    quadrant-1 Batteries included
    quadrant-2 Harness as library
    quadrant-3 Building blocks
    quadrant-4 Quick agents
    LangGraph: [0.2, 0.35]
    Eino: [0.3, 0.3]
    Vercel AI SDK: [0.35, 0.15]
    OpenAI Agents SDK: [0.6, 0.35]
    smolagents: [0.65, 0.25]
    Google ADK: [0.6, 0.6]
    MS Agent Framework: [0.5, 0.65]
    CrewAI: [0.8, 0.55]
    Mastra: [0.6, 0.7]
    Claude Agent SDK: [0.75, 0.85]
```

The positions are a judgment call for orientation, not a measurement. The useful question is the axis itself: do you want to **write the loop** or **configure an agent**?

### How to choose

Work through these in order. Earlier constraints usually decide the answer.

1. **Language and stack.** Go service → Eino or ADK Go. Next.js app → Vercel AI SDK or Mastra. .NET shop → Microsoft Agent Framework. Python → most options.
2. **What kind of agent.** A coding or ops agent that needs files, shell, and permissions → a harness-style SDK (Claude Agent SDK) saves the most work. A chat feature in a web app → a UI-oriented toolkit. A long-running business process with approvals → something with durable checkpoints and interrupts (LangGraph, Microsoft Agent Framework, ADK workflows, Mastra workflows).
3. **Model strategy.** Committed to one provider → its own SDK usually exposes provider-specific features most directly. Need to switch or mix providers → a provider-agnostic layer, and test that the features you need (tool calling, structured output, caching) actually work through it.
4. **Control vs speed.** Need exact control over prompts, context, and flow → low-level graphs or no framework. Need a demo this week → a high-level agent API.
5. **Operations.** Tracing, evals, deployment target, and license. Note that some projects mix open-source and source-available code.
6. **Health.** Recent releases, open issues, migration history. Prefer projects whose deprecations come with migration guides.

### Framework vs no framework

| You gain | You give up |
|---|---|
| Less boilerplate for tools, loops, retries, streaming | Visibility: prompts and context assembly can be hidden |
| Persistence, interrupts, parallelism you'd otherwise build | Some control over exactly what reaches the model |
| Integrations (vector stores, MCP, UIs, tracing) | Dependency weight and upgrade churn (renames, deprecations) |
| Shared vocabulary for a team | Debugging through layers you didn't write |

Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) suggests starting with direct LLM API calls, since many patterns take only a few lines. If you use a framework, make sure you understand the underlying code. A practical rule: **you should be able to write the 30-line version of whatever the framework does for you.** If you can't, learn that first. If you can, the framework is a time-saver you can debug.

## Code example

The same "agent with one tool" in three SDKs, to show the shape rather than the details (check each SDK's docs for current signatures):

```python
# OpenAI Agents SDK
from agents import Agent, Runner, function_tool

@function_tool
def get_weather(city: str) -> str:
    """Current weather for a city."""
    return f"{city}: 18 °C, light rain"

agent = Agent(name="Assistant", instructions="Be concise.", tools=[get_weather])
print(Runner.run_sync(agent, "Weather in Paris?").final_output)
```

```python
# LangChain v1 (builds a LangGraph graph underneath)
from langchain.agents import create_agent
from langchain.tools import tool

@tool
def get_weather(city: str) -> str:
    """Current weather for a city."""
    return f"{city}: 18 °C, light rain"

agent = create_agent(model="anthropic:claude-opus-5-5", tools=[get_weather], system_prompt="Be concise.")
result = agent.invoke({"messages": [{"role": "user", "content": "Weather in Paris?"}]})
```

```python
# Claude Agent SDK: the Claude Code harness, with its built-in file and shell tools
import anyio
from claude_agent_sdk import query, ClaudeAgentOptions

async def main():
    options = ClaudeAgentOptions(allowed_tools=["Read", "Grep"], max_turns=5)
    async for message in query(prompt="Summarize README.md", options=options):
        print(message)

anyio.run(main)
```

The first two give you a loop around *your* tools. The third gives you a full harness with its own tools and permission system. That difference matters more than any API detail.

## Common misconceptions

::: warning "Pick the most popular framework and you're safe"
Popularity helps with docs and answers, but the best fit depends on language, agent type, and how much control you need. A widely used framework that hides the prompt can be the wrong choice for an agent whose quality depends on context engineering.
:::

::: warning "Frameworks lock you into a model provider"
Several are explicitly provider-agnostic (OpenAI Agents SDK, Google ADK, Vercel AI SDK, Mastra, LangChain). The real lock-in is usually provider-specific *features* (hosted tools, caching, thinking modes) and your own code written against framework abstractions.
:::

::: warning "Multi-agent frameworks make multi-agent systems a good idea"
They make multi-agent systems *easy to build*, not *necessary*. Many tasks do better with one well-equipped agent. See [Single-agent vs multi-agent](./single-vs-multi-agent).
:::

::: warning "Once I adopt a framework I can't go lower"
Most let you drop down: custom nodes in LangGraph, custom tools and models elsewhere, or a direct API call for one step. Design your code so the critical parts (prompts, tool implementations, evals) don't depend on the framework.
:::

## Discussion questions

- For your current project, which two constraints from "How to choose" decide the framework?
- Take `05-langgraph-basics` and sketch it in a second framework. What maps cleanly and what doesn't?
- Which framework features would you be unwilling to rebuild yourself: checkpoints, tracing, UI streaming?
- How would you contain the risk of a framework being renamed or archived, as AutoGen was?

## References

- Official repositories and docs linked in the table above, in particular [LangGraph docs](https://docs.langchain.com/oss/python/langgraph/overview), [OpenAI Agents SDK docs](https://openai.github.io/openai-agents-python/), [Claude Agent SDK docs](https://platform.claude.com/docs/en/agent-sdk/python), [ADK docs](https://adk.dev/), [Microsoft Agent Framework](https://github.com/microsoft/agent-framework), [smolagents docs](https://huggingface.co/docs/smolagents/index), [Mastra docs](https://mastra.ai/docs), [AI SDK docs](https://ai-sdk.dev/docs), [AgentScope docs](https://docs.agentscope.io/)
- Microsoft, [AutoGen → Microsoft Agent Framework migration guide](https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) (on when and how to use frameworks)
- Gao et al., [AgentScope: A Flexible yet Robust Multi-Agent Platform](https://arxiv.org/abs/2402.14034), 2024
