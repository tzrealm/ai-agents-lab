# AI Agent 学习路线

> **一句话总结**：2026 年主流路线的主线基本一致——打基础 → 单个 Agent → 吃透一个框架 → 多 Agent 与设计模式 → 评估与上线部署。先用最简单的方案，确实需要了再加复杂度。

::: info 关于本路线
整理于 2026 年 12 月，来源是公开的学习路线、课程页面和文章（见[参考资料](#参考资料)）。没有公认的权威路线，来源多为博客，时长仅供参考。课程内容、证书和价格经常变化，报名前请以官方页面为准。
:::

## 总览

```mermaid
flowchart LR
    S0[0. 基础] --> S1[1. LLM 应用基础]
    S1 --> S2[2. 单个 Agent]
    S2 --> S3[3. 框架与 MCP]
    S3 --> S4[4. 多 Agent 与设计模式]
    S4 --> S5[5. 生产化 AgentOps]
```

总时长各家说法差别很大：从 12 周到 4–6 个月不等；从 Python 和机器学习从零学起的路线会写到 8–12 个月。

## 各阶段

| 阶段 | 学什么 | 动手练习 | 参考时长 |
|---|---|---|---|
| **0. 基础** | Python、调用 HTTP API、JSON、异步；LLM 基本概念（token、上下文窗口、temperature） | 用 SDK 调一次 LLM API | 1–2 周（已会写代码可跳过） |
| **1. LLM 应用基础** | 提示词工程（Prompt Engineering）、结构化输出、**工具调用（Function Calling）**、检索增强生成（RAG） | 做一个能查自己文档的问答机器人 | 2–4 周 |
| **2. 单个 Agent** | **ReAct**（推理 + 行动）循环、规划、短期与长期记忆、出错重试 | 不用框架，手写一个 Agent 循环 | 2–3 周 |
| **3. 框架与协议** | **深入学一个**框架：LangGraph（有状态工作流）、CrewAI（多角色协作）、AutoGen / Microsoft Agent Framework（Agent 间对话）或 smolagents；学习 **MCP（Model Context Protocol）**，它正在成为工具接入的统一标准 | 用框架重写阶段 2 的 Agent，并接入一个 MCP server | 3–4 周 |
| **4. 多 Agent 与设计模式** | 提示词链（Prompt Chaining）、路由（Routing）、并行（Parallelization）、**编排者-执行者（Orchestrator-Workers）**、**评估者-优化者（Evaluator-Optimizer）**、人工介入（Human-in-the-loop） | 做一个研究助手：一个编排 Agent 加多个子 Agent | 3–4 周 |
| **5. 生产化（AgentOps）** | 评估（Evals）、链路追踪（Tracing）、成本与延迟监控、权限与安全（如提示词注入）、部署 | 给阶段 4 的项目补上评估集和 tracing | 持续进行 |

## 核心设计模式

出自 Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)，这是该主题被引用最多的文章：

| 模式 | 思路 | 适用场景 |
|---|---|---|
| 提示词链 | 把任务拆成固定的顺序步骤 | 任务能清晰地拆成几步 |
| 路由 | 先对输入分类，再交给专门的处理逻辑 | 不同类型的输入需要不同处理 |
| 并行 | 固定的子任务并发执行，或同一任务跑多次投票 | 子任务互相独立，或需要更高置信度 |
| 编排者-执行者 | 中心模型动态拆解任务并分派给执行者 | 子任务无法事先确定 |
| 评估者-优化者 | 一个负责生成，另一个负责评审，循环改进 | 有清晰的评估标准，且迭代能带来可衡量的提升 |

::: tip 先从简单开始
普遍建议：一次写好提示词、带上工具的 LLM 调用往往就够了。只有在简单方案明显不够用时，才升级到工作流，再升级到自主 Agent。
:::

## 2026 年的趋势

- **从单次工具调用转向有状态的编排**：状态机、持久化状态、关键步骤由人审批。
- **面向企业落地**：权限、链路追踪、成本监控和评估成为重点——团队能不能放心使用这个 Agent？
- **工具接入标准化**：MCP 被广泛采用，成为 Agent 连接工具和数据的方式。

## 推荐资源

全部免费，或可以免费旁听。

| 资源 | 说明 |
|---|---|
| [Anthropic — Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) | 讲设计模式的经典文章，**建议第一篇读**。文章自己注明 2024 年 12 月之后工具生态变化很大 |
| [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course) | 被引用最多的入门课：smolagents、LlamaIndex、LangGraph、记忆、多步推理、部署；证书免费，不限时间 |
| [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) | 约十节相互独立的课，配可运行的 Python 代码，有多种语言翻译（含中文）；偏向微软技术栈 |
| DeepLearning.AI — *Agentic AI*（Andrew Ng）、*AI Agents in LangGraph* | 可免费旁听，证书收费；LangGraph 课程约 2–3 小时 |
| Anthropic Academy（MCP 相关课程） | 免费，约 90 分钟上手 MCP |
| [ForceInjection/AI-fundamentals 的中文路线](https://github.com/ForceInjection/AI-fundamentals/blob/main/08_agentic_system/agent_course_hub/2026-agent-learning-roadmap-blog.md) | 中文，估计 4–6 个月 |

::: tip 国内访问
Hugging Face 在国内访问可能不稳定，可尝试其镜像站；Microsoft 课程的 GitHub 仓库提供中文翻译。
:::

## 对应本站的内容规划

阶段 0 位于[预备知识](/zh/foundations/)，阶段 1–5 位于[构建 Agent](/zh/agents/)。

| 阶段 | Wiki 文章（计划） | 子项目（计划） |
|---|---|---|
| 0 | [Transformer 与注意力机制](/zh/foundations/transformer) | [`foundations-gradient-descent`](/zh/projects/foundations-gradient-descent) ✅ |
| 1 | 工具调用、RAG | `agents-rag-demo` |
| 2 | ReAct | `agents-react-from-scratch`——纯 Python，不用框架 |
| 3 | MCP、框架对比 | `agents-mcp-server`、`agents-langgraph-basics` |
| 4 | 设计模式 | `agents-research-assistant`——编排 Agent + 子 Agent |
| 5 | 评估 | 给上面的项目补上 `evals/` 目录 |

## 讨论问题

- 什么时候固定的工作流比自主 Agent 更合适？
- 让 Agent 操作真实系统之前，最少需要监控哪些东西？
- 哪个框架适合你的场景？不用框架又会失去什么？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course)
- Microsoft, [AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) · [发布文章](https://devblogs.microsoft.com/agent-framework/ai-agents-for-beginners-course-10-lessons-teaching-you-how-to-start-building-ai-agents/)
- [How to Learn AI Agents in 2026: A Step-by-Step Roadmap](https://aqsazafar81.substack.com/p/how-to-learn-ai-agents-in-2026-a)
- [How to Learn Agentic AI in 2026: The 6-Stage Roadmap](https://rockybhatia.substack.com/p/how-to-learn-agentic-ai-in-2026-the)
- [Agentic AI Self-Study Roadmap 2026 — Scaler](https://www.scaler.com/blog/agentic-ai-roadmap/)
- [Agentic AI Roadmap — upGrad](https://www.upgrad.com/blog/agentic-ai-roadmap/)
- [The AI Agents Roadmap Nobody Is Talking About (2026 Edition) — DEV](https://dev.to/cypriantinasheaarons/the-ai-agents-roadmap-nobody-is-talking-about-2026-edition-5774)
- [Best Courses to Learn AI Agents in 2026 — Scrimba](https://scrimba.com/articles/best-courses-to-learn-ai-agents-and-agentic-ai-in-2026)
- [从零基础到掌握 AI Agent 开发与部署的系统学习路径 — CSDN](https://adg.csdn.net/6a5b3914662f9a54cb908f7c.html)
- [AI Agent 开发工程师学习路线 — CSDN](https://damodev.csdn.net/6a999f03ad02a26528f7ba60.html)
- [ForceInjection/AI-fundamentals — 2026 Agent 学习路线](https://github.com/ForceInjection/AI-fundamentals/blob/main/08_agentic_system/agent_course_hub/2026-agent-learning-roadmap-blog.md)
