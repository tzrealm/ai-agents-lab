# 框架概览与选型

> **一句话总结**：Agent 框架封装的都是那几样东西：模型抽象、工具、循环、状态与记忆、多 Agent 协作、持久化和追踪。它们的区别在于**编程语言**、**给你多少控制权**（底层的图，还是高层的 Agent）、**偏向哪家模型提供商**，以及**主要用来做什么**（编程 Harness、多 Agent 团队、全栈 Web 应用）。先了解有哪些选择，再按自己的条件挑一个，深入掌握；框架碍事时，随时可以退回去写普通代码。

## 背景与动机

到这里，你已经写过一个工具调用循环（[`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop)）、一个 ReAct Agent（[`03-react-agent`](/zh/projects/03-react-agent)），又把同一个 Agent 改写成了 LangGraph 图（[`05-langgraph-basics`](/zh/projects/05-langgraph-basics)）。要评估框架，这是最好的准备：你知道哪些部分真正难、哪些只是样板代码，所以能判断框架到底帮你省了什么。

这个领域变化很快，项目会改名、合并或归档。比如微软的 AutoGen 仓库已经归档，新用户会被引导到 Microsoft Agent Framework。下面的描述来自各项目官方仓库或文档（截至 2026 年底），做决定前请再看一眼链接。

## 核心概念

### 框架提供了什么

| 组成部分 | 含义 | 你在哪里亲手实现过 |
|---|---|---|
| 模型抽象 | 用一套接口对接多家提供商 | 阶段 2（`LLMProvider`） |
| 工具 | 从函数生成 schema、执行、错误处理 | 阶段 2 |
| Agent 循环 | 调用模型 → 执行工具 → 重复 → 停止 | 阶段 3 |
| 状态与记忆 | 历史、压缩、长期存储 | 阶段 3、4 |
| 编排 | 图、交接（Handoff）、并行分支、子 Agent | 阶段 5、6 |
| 持久化与人工介入 | 检查点、暂停/恢复、审批 | 阶段 5（LangGraph） |
| 可观测性 | 每次模型调用和工具调用的追踪记录 | 阶段 8 |
| 集成 | MCP、向量库、托管工具、UI | 阶段 4、5 |

### 主流框架一览

| 框架 | 语言 | 定位（来自项目自己的描述） | 擅长 |
|---|---|---|---|
| [LangChain](https://github.com/langchain-ai/langchain) / [LangGraph](https://github.com/langchain-ai/langgraph) | Python、TypeScript | LangChain：高层 Agent 与集成；LangGraph：底层有状态图 | 自定义控制流、持久化、中断，集成生态庞大 |
| [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) | Python、TypeScript | "轻量而强大的多 Agent 工作流框架" | 基本概念很少：Agent、工具、交接、护栏（guardrails）、会话、追踪；支持语音和实时 Agent；不绑定提供商 |
| [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) | Python、TypeScript | 把 Claude Code 的 Agent Harness 做成库（Python 包内置了 Claude Code CLI） | 自带文件、shell、代码工具，权限控制、子 Agent、MCP；适合编程和运维类 Agent |
| [Google ADK](https://github.com/google/adk-python) | Python、Java、Go、TypeScript（另有 Kotlin） | 用于构建、评估和部署 Agent 的"代码优先工具包"；针对 Gemini 优化，但不绑定模型 | 多 Agent 层级、基于图的工作流运行时（ADK 2.0）、内置评估、Google Cloud 部署 |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) | Python、.NET（Go 在单独仓库） | AutoGen 和 Semantic Kernel 的后续项目，面向"生产级 AI Agent 与多 Agent 工作流" | 基于图的工作流（顺序、并发、交接、群组）、检查点、人工介入、OpenTelemetry、Azure 集成 |
| [AutoGen](https://github.com/microsoft/autogen) | Python、.NET | 多 Agent 对话框架。**已归档**，不再维护 | 作为历史参考；请迁移到 Microsoft Agent Framework |
| [Semantic Kernel](https://github.com/microsoft/semantic-kernel) | C#、Python、Java | 不绑定模型的企业级 AI 应用 SDK；README 现在说明后续项目是 Microsoft Agent Framework | 插件、企业 .NET / Java 技术栈、已有的 SK 代码库 |
| [CrewAI](https://github.com/crewAIInc/crewAI) | Python | "角色扮演式自主 AI Agent"，分为 Crews（自主协作）和 Flows（事件驱动控制） | 快速搭建按角色分工的多 Agent 团队原型 |
| [smolagents](https://github.com/huggingface/smolagents) | Python | "一个用代码思考的极简 Agent 库" | `CodeAgent` 把要做的操作写成 Python 代码；核心很小（据 README 约 1,000 行）；集成 Hugging Face Hub |
| [Mastra](https://github.com/mastra-ai/mastra) | TypeScript | 面向 AI 应用和 Agent 的 TypeScript 框架 | Agent、支持暂停/恢复的图工作流、记忆、RAG、评估、可观测性、MCP 服务器，集成 React / Next.js |
| [Vercel AI SDK](https://github.com/vercel/ai) | TypeScript | 面向 AI 应用和 Agent 的"不绑定提供商的 TypeScript 工具包" | 统一的模型 API，为 React、Svelte、Vue、Angular 提供流式 UI Hook；全栈 Web 应用 |
| [AgentScope](https://github.com/agentscope-ai/agentscope) | Python | Agent 框架，最早出自阿里巴巴 ModelScope 团队（[论文](https://arxiv.org/abs/2402.14034)），现为 2.0 版本 | 多 Agent 应用、实时语音 Agent、流水线 |
| [Eino](https://github.com/cloudwego/eino) | Go | 字节跳动 CloudWeGo 出品的 LLM 应用框架，借鉴 LangChain 和 Google ADK，遵循 Go 语言惯例 | Go 服务：组件、图编排，以及支持中断/恢复的 Agent 开发套件 |

### 大致分布图

```mermaid
quadrantChart
    title 控制力与抽象程度
    x-axis 底层控制 --> 高层 Agent
    y-axis 通用 --> 自带一套运行方式
    quadrant-1 功能齐全
    quadrant-2 以库提供的 Harness
    quadrant-3 基础组件
    quadrant-4 快速上手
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

这些位置是主观判断，不是测量结果，只用来帮你有个大致印象。真正有用的是坐标轴本身：你想**自己写循环**，还是**配置一个 Agent**？

### 如何选择

按顺序过一遍，通常靠前的几条就能决定答案。

1. **语言和技术栈。** Go 服务 → Eino 或 ADK Go；Next.js 应用 → Vercel AI SDK 或 Mastra；.NET 团队 → Microsoft Agent Framework；Python → 大多数选项都行。
2. **Agent 的类型。** 需要文件、shell 和权限控制的编程或运维 Agent → Harness 类的 SDK（Claude Agent SDK）最省事；Web 应用里的聊天功能 → 面向 UI 的工具包；要运行很久、带审批的业务流程 → 选有持久检查点和中断的（LangGraph、Microsoft Agent Framework、ADK 工作流、Mastra 工作流）。
3. **模型策略。** 只用一家提供商 → 它自家的 SDK 通常能最直接地用上它的特有功能；需要切换或混用 → 选不绑定提供商的抽象层，并实际测一下你需要的功能（工具调用、结构化输出、缓存）是不是真的能用。
4. **控制与速度。** 需要精确控制提示词、上下文和流程 → 底层图或不用框架；这周就要出 demo → 高层 Agent API。
5. **运维。** 看追踪、评估、部署环境和许可证。注意有些项目同时包含开源和"源码可见（source-available）"的代码。
6. **项目健康度。** 看近期有没有发布新版本、有多少未关闭的 issue、以前怎样处理迁移。优先选择弃用功能时会提供迁移指南的项目。

### 用框架与不用框架

| 你得到 | 你放弃 |
|---|---|
| 少写工具、循环、重试、流式输出的样板代码 | 可见性：可能看不到提示词和上下文是怎么拼出来的 |
| 原本要自己实现的持久化、中断、并行 | 对"到底什么进入了模型"的部分控制权 |
| 集成（向量库、MCP、UI、追踪） | 依赖体积和升级成本（改名、弃用） |
| 团队有共同的术语 | 调试时要穿过好几层不是你写的代码 |

Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 建议从直接调用 LLM API 开始，因为很多模式只需几行代码；如果使用框架，一定要理解底层代码。一条实用的原则：**框架替你做的任何事，你都应该能自己写出 30 行的版本**。写不出来，就先学会；写得出来，框架就只是帮你省时间，出了问题你也能调试。

## 代码示例

同一个"带一个工具的 Agent"在三个 SDK 里的写法。重点看整体结构，不用管细节（具体签名以各 SDK 最新文档为准）：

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

前两个给你一个循环，工具是*你自己的*；第三个给你一整套 Harness，自带工具和权限系统。这个区别比任何 API 细节都重要。

## 常见误区

::: warning "选最流行的框架就不会错"
流行的框架文档多、问题容易搜到，但合不合适，要看语言、Agent 类型和你需要多少控制权。如果 Agent 的质量很依赖上下文工程，而框架又把提示词藏了起来，那么再流行也可能选错。
:::

::: warning "框架会把你绑死在某家模型提供商上"
不少框架明确不绑定提供商（OpenAI Agents SDK、Google ADK、Vercel AI SDK、Mastra、LangChain）。真正让你难以更换的，通常是提供商特有的*功能*（托管工具、缓存、思考模式），以及你按框架的抽象写的代码。
:::

::: warning "有了多 Agent 框架，多 Agent 系统就是好主意"
多 Agent 框架只是让多 Agent 系统*容易搭建*，不代表它*有必要*。很多任务交给一个工具齐全的单 Agent，效果更好。见[单 Agent 与多 Agent](./single-vs-multi-agent)。
:::

::: warning "用了框架就没法往底层走"
大多数框架都允许你深入底层：在 LangGraph 里写自定义节点，在其他框架里用自定义工具和模型，或者某一步直接调用 API。写代码时，让关键部分（提示词、工具实现、评估）不依赖框架。
:::

## 讨论问题

- 对你当前的项目来说，"如何选择"里的哪两条决定了用什么框架？
- 试着用另一个框架写出 `05-langgraph-basics` 的草稿。哪些部分能直接对应，哪些不能？
- 哪些框架功能你不愿意自己重写：检查点、追踪、UI 流式输出？
- 框架可能像 AutoGen 那样归档，也可能改名，你会怎样控制这种风险？

## 参考资料

- 上表中链接的各官方仓库和文档，特别是 [LangGraph 文档](https://docs.langchain.com/oss/python/langgraph/overview)、[OpenAI Agents SDK 文档](https://openai.github.io/openai-agents-python/)、[Claude Agent SDK 文档](https://platform.claude.com/docs/en/agent-sdk/python)、[ADK 文档](https://adk.dev/)、[Microsoft Agent Framework](https://github.com/microsoft/agent-framework)、[smolagents 文档](https://huggingface.co/docs/smolagents/index)、[Mastra 文档](https://mastra.ai/docs)、[AI SDK 文档](https://ai-sdk.dev/docs)、[AgentScope 文档](https://docs.agentscope.io/)
- Microsoft，[AutoGen → Microsoft Agent Framework 迁移指南](https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/)
- Anthropic，[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)（讲了什么时候用框架、怎么用）
- Gao 等，[AgentScope: A Flexible yet Robust Multi-Agent Platform](https://arxiv.org/abs/2402.14034)，2024
