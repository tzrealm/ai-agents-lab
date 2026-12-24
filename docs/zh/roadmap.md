# AI Agent 学习路线

> **一句话总结**：Agent = LLM + Context + Tools。先弄懂核心循环，再学上下文与记忆，然后是工具生态与框架、多 Agent 系统，接着拆解真实的编程 Agent，再学怎么让 Agent 稳定上线。进阶专题和毕业项目放在最后。

::: info 关于本路线
2026 年 12 月整理，参考了网上公开的学习路线和课程，主要有 [Zero2Agent](https://onefly.top/zero2Agent/learn-agent-basic/index.html)、Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)、[Hugging Face Agents Course](https://huggingface.co/learn/agents-course) 和 [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners)（见[参考资料](#参考资料)）。文中提到的时长仅供参考。
:::

## 前置要求

做 Agent **不需要**机器学习背景，不懂梯度下降、Transformer 内部原理也没关系。你需要：

- 能熟练写 Python（或 TypeScript），会调用 HTTP API
- 用过 ChatGPT、Claude、Cursor 这类工具
- 大致知道 token 和上下文窗口是什么，其余的阶段 2 会讲

## 总览

```mermaid
flowchart TD
    S1[1. 核心概念] --> S2[2. LLM API<br/>与工具调用]
    S2 --> S3[3. 单 Agent<br/>循环、上下文<br/>与记忆]
    S3 --> S4[4. RAG 与知识]
    S3 --> S5[5. 工具生态与框架]
    S4 --> S6[6. 多 Agent<br/>与设计模式]
    S5 --> S6
    S6 --> S7[7. 编程 Agent<br/>与 Harness 拆解]
    S7 --> S8[8. 生产化<br/>评估、安全<br/>基础设施]
    S8 --> S9[9. 进阶专题 - 选学]
    S8 --> C[毕业项目]
```

| 阶段 | 主题 | 实践项目 |
|---|---|---|
| 1 | 核心概念 | — |
| 2 | LLM API 与工具调用 | [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) |
| 3 | 单 Agent：循环、上下文与记忆 | [`03-react-agent`](/zh/projects/03-react-agent) |
| 4 | RAG 与知识 | [`04-rag-pipeline`](/zh/projects/04-rag-pipeline) |
| 5 | 工具生态与框架 | [`05-mcp-server`](/zh/projects/05-mcp-server)、[`05-langgraph-basics`](/zh/projects/05-langgraph-basics) |
| 6 | 多 Agent 与设计模式 | [`06-research-assistant`](/zh/projects/06-research-assistant) |
| 7 | 编程 Agent 与 Harness 拆解 | [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) |
| 8 | 生产化：评估、安全、基础设施 | [`08-agent-evals`](/zh/projects/08-agent-evals) |
| 9 | 进阶专题（选学） | 任选一个 |
| ★ | 毕业项目 | `capstone-*` |

## 阶段 1 · 核心概念

写代码之前，先把基本概念弄清楚。

- 什么是 Agent：让大模型在循环里自己决定下一步做什么，直到完成目标
- **工作流（Workflow）与 Agent 的区别**：流程由代码事先写好，还是由模型边做边决定，以及各自适合什么场景
- 核心组成：模型、上下文（指令、历史、检索到的数据）、工具、状态、控制循环——*Agent = LLM + Context + Tools*
- 为什么很多 Agent Demo 一上线就不稳定：错误累积、无限循环、上下文跑偏、工具约定不牢靠
- 什么时候**不该**做 Agent

## 阶段 2 · LLM API 与工具调用

所有 Agent 都是用这些基本功能搭起来的。

- Messages API：角色、系统提示词（System Prompt）、多轮对话、token 限制、采样参数
- **结构化输出（Structured Output）**：JSON Schema 与带类型的响应
- **工具调用（Tool Calling）** 的完整流程：定义工具 → 模型发起调用 → 执行 → 返回结果 → 模型继续
- 流式事件、并行工具调用、如何把工具结果和对应的调用匹配起来
- 工具的提示词怎么写：让模型看得懂、用得对的工具名、描述和参数说明
- SDK 对比：Anthropic SDK（Messages API + Tool Use）、OpenAI Agents SDK（Agent、Tool、Handoff）、Google genai SDK

**项目 — [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop)**：完整的工具调用循环。测试用输出固定的假模型，不需要 API key；也可以换成真实模型。

## 阶段 3 · 单 Agent：循环、上下文与记忆

- **Agent 循环 / ReAct**：推理 → 行动 → 观察 → 重复；停止条件与循环次数上限
- **上下文、状态与记忆（Context、State、Memory）**：每一轮往上下文窗口里放什么，哪些要留到下一轮，哪些要留到下一次会话
- **上下文工程（Context Engineering）**：系统地设计给模型看的内容：指令、工具结果、检索到的知识，以及哪些不该放
- **上下文压缩（Context Compaction）**：总结和裁剪历史，让长会话能继续下去
- **规划（Planning）**：用明确的任务清单（如 todo 工具）让 Agent 不跑偏
- **反思（Reflection）** 与自我纠错
- **循环工程（Loop Engineering）**：让 Agent 根据反馈（测试、linter、校验器）反复修改，直到结果正确
- 错误处理：工具失败、重试与恢复

**项目 — [`03-react-agent`](/zh/projects/03-react-agent)**：用纯 Python 从零写一个 ReAct Agent，带 todo 规划、短期记忆和上下文压缩。

## 阶段 4 · RAG 与知识

- RAG 能解决什么问题（以及哪些问题要靠规划和反思解决）
- 基础流程：分块 → 嵌入（Embedding）→ 向量检索 → 重排序（Rerank）→ 带引用的生成
- 进阶检索：混合检索（关键词 + 向量）、上下文检索（Contextual Retrieval）、GraphRAG
- Agentic RAG：让 Agent 自己决定何时检索、检索什么
- 记忆架构：情景记忆与语义记忆、长期记忆存储

**项目 — [`04-rag-pipeline`](/zh/projects/04-rag-pipeline)**：先对本站文档做检索问答，再升级为由 Agent 自己决定怎么检索。

## 阶段 5 · 工具生态与框架

- **MCP（Model Context Protocol）**：server、client、tools、resources、prompts；传输方式；哪些操作需要审批
- **Skills**：按需加载领域知识和指令，而不是把上下文塞满
- 深入 **LangGraph**：State、Node、Graph；顺序图；条件边；并行分发与汇总（Fan-out / Fan-in）；提示词链；检查点
- 框架概览：了解有哪些框架、各自为什么出现，然后**深入学一个**：

| 框架 | 语言 | 定位 |
|---|---|---|
| LangChain / LangGraph | Python、TS | 使用最广；LangGraph 用于有状态图 |
| OpenAI Agents SDK | Python、TS | 轻量的 Agent、Tool、Handoff |
| Claude Agent SDK | Python、TS | 把 Claude Code 背后的 Harness 做成了库 |
| Google ADK | Python、Java | Google 官方的 Agent 开发套件 |
| AutoGen / Microsoft Agent Framework | Python、.NET | 多 Agent 对话 |
| Semantic Kernel | C#、Python、Java | 微软的企业级 AI SDK |
| CrewAI | Python | 基于角色的多 Agent 团队 |
| smolagents | Python | 极简，Agent 通过写代码来执行操作 |
| Mastra | TypeScript | TypeScript 原生 Agent 框架 |
| Vercel AI SDK | TypeScript | 全栈 AI 应用 |
| AgentScope | Python | 阿里的多 Agent 框架 |
| Eino | Go | 字节跳动的 Go 语言 Agent 框架 |

- 用不用框架：各有什么得失

**项目 — [`05-mcp-server`](/zh/projects/05-mcp-server)**（一个提供几个实用工具的 MCP server）**和 [`05-langgraph-basics`](/zh/projects/05-langgraph-basics)**（用 LangGraph 重写阶段 3 的 Agent）。

## 阶段 6 · 多 Agent 与设计模式

- 用单 Agent 还是多 Agent：什么时候拆分才真的有用
- 工作流模式：提示词链、路由、并行
- **编排者-执行者（Orchestrator-Workers）** 与 **评估者-优化者（Evaluator-Optimizer）**
- **子 Agent（Subagent）** 与上下文隔离：把子任务交出去，让主 Agent 的上下文保持干净
- Agent 之间的交接（Handoff）
- Agent 团队：共享任务板、结构化的通信协议、自行分工的团队
- 并行 Agent 的隔离（例如每个 Agent 一个 git worktree）
- 人工介入（Human-in-the-loop）：审批与中断

**项目 — [`06-research-assistant`](/zh/projects/06-research-assistant)**：编排者负责规划，同时派出多个研究子 Agent，再经过评估者把关，合并成最终结果。

## 阶段 7 · 编程 Agent 与 Harness 拆解

编程 Agent 是目前实际应用最成功的一类 Agent。拆开来看，就能学到成熟的 Agent 是怎么设计的。

- 什么是 **Harness**：包在模型外面的运行时，包括循环、工具、权限、会话、扩展
- 案例对比：看几个真实的 Harness 怎么解决同样的问题
  - **Claude Code**：Agent 循环、工具调用、todo 规划、子 Agent、Skills、上下文压缩、任务系统、后台任务、Agent 团队、worktree 隔离、hooks
  - **OpenAI Codex CLI**：分层配置、审批策略、操作系统自带的沙箱、MCP 集成、SDK
  - 其他开源 Harness（如 Pi、OpenClaw、DeepSeek Harness）：模型厂商适配层、插件/扩展体系、事件流
- 共同的设计问题：
  - 工具流水线：为什么"能做"不等于"允许做"
  - 权限与审批模式；沙箱与系统隔离
  - 一切以会话日志为准；会话的恢复与分叉
  - 任务进行中，用户插话或打断怎么处理
  - 使用入口：同一套运行时同时支持 CLI、IDE 和 Web
- 在日常开发中用好编程 Agent

**项目 — [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent)**：一个最小的编程 Agent，包含文件和 shell 工具、权限检查、会话日志和上下文压缩。

## 阶段 8 · 生产化：评估、安全、基础设施

- **评估（Evals）**：构建评估集、任务成功率指标、LLM 评审（LLM-as-Judge）、回归测试
- **评估驱动开发**：根据评估结果来改提示词、工具和工作流
- 可观测性：追踪（Tracing）、成本与延迟监控
- **安全**：提示词注入（Prompt Injection）、把信任边界放在模型之外、最小权限工具、沙箱、密钥管理
- 容错：超时、重试、幂等工具、降级方案
- Agent 基础设施：从 Harness 到生产环境，包括异步与事件驱动架构、队列、长时间运行的任务、部署

**项目 — [`08-agent-evals`](/zh/projects/08-agent-evals)**：给一个小 Agent 搭一套评估框架：YAML 评估集，按结果、执行轨迹和 LLM 评审打分的评分器，pass@k 与 pass^k，JSONL 追踪记录，以及 CI 回归检查。

## 阶段 9 · 进阶专题（选学）

按需选择：

- **多模态与实时 Agent**：视觉、语音 Agent、计算机操作（Computer Use）
- **Agent 自我进化**：不改模型权重也能越用越好，靠的是积累技能、记忆和改进提示词
- **Agent 训练**：用 Agent 执行轨迹做 SFT（损失掩码，Loss Masking）、Agent 强化学习（PPO 与 GRPO 对比）、数据混合、训练环境与沙箱、从训练到部署
- **深度研究 Agent（Deep Research Agent）**

## 毕业项目

把学到的东西用起来，做一个完整的 Agent 产品。建议按这些步骤推进：

1. PRD：问题、用户、成功指标
2. 系统架构设计
3. Query Engine（核心循环）
4. Tools 与 Skills
5. 知识库
6. 上下文与记忆
7. 权限与会话
8. Hooks 与命令
9. 子 Agent 编排
10. 评估
11. Web UI、部署与演示

## 核心设计模式

出自 Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)：

| 模式 | 思路 | 适用场景 |
|---|---|---|
| 提示词链 | 把任务拆成几步，按固定顺序执行 | 任务能清楚地拆成几步 |
| 路由 | 先给输入分类，再交给对应的处理逻辑 | 不同类型的输入要用不同方式处理 |
| 并行 | 几个固定的子任务同时跑，或者同一任务跑多次再投票 | 子任务互不依赖，或者希望结果更可靠 |
| 编排者-执行者 | 由一个中心模型根据情况拆任务，再分给执行者 | 事先不知道有哪些子任务 |
| 评估者-优化者 | 一个负责生成，另一个负责挑问题，反复改进 | 有明确的评估标准，而且多改几轮确实有效 |

::: tip 先从简单开始
很多时候，写好提示词、配上工具，调用一次 LLM 就够了。简单方案明显不够用时，再换成工作流；还不够，再用自主 Agent。
:::

## 推荐资源

| 资源 | 说明 |
|---|---|
| [Anthropic — Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) | 讲设计模式的经典文章，**建议第一篇读** |
| [Zero2Agent](https://onefly.top/zero2Agent/learn-agent-basic/index.html) | 中文教程，13 个模块：基础、LangGraph、SDK、框架概览、Harness 深入拆解（Claude Code、Codex CLI、Pi、DeepSeek Harness）、训练和毕业项目 |
| [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course) | smolagents、LlamaIndex、LangGraph；证书免费 |
| [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) | 每节课独立成篇，配有可运行的代码，有中文翻译 |
| DeepLearning.AI — *Agentic AI*、*AI Agents in LangGraph* | 可以免费听课，证书收费 |
| Anthropic Academy（MCP 相关课程） | 免费，约 90 分钟上手 MCP |

## 讨论问题

- 什么情况下，固定的工作流比自主 Agent 更合适？
- 哪些内容该直接放进上下文窗口，哪些该用到时再检索？
- 为什么工具"能做"某件事，不代表就该"允许"它做？
- 让 Agent 操作真实系统之前，至少要评估和监控哪些东西？

## 参考资料

- Zero2Agent，[Agent Basic 与 Learning Map](https://onefly.top/zero2Agent/learn-agent-basic/index.html)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course)
- Microsoft, [AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners)
- [How to Learn AI Agents in 2026: A Step-by-Step Roadmap](https://aqsazafar81.substack.com/p/how-to-learn-ai-agents-in-2026-a)
- [How to Learn Agentic AI in 2026: The 6-Stage Roadmap](https://rockybhatia.substack.com/p/how-to-learn-agentic-ai-in-2026-the)
- [Agentic AI Self-Study Roadmap 2026 — Scaler](https://www.scaler.com/blog/agentic-ai-roadmap/)
- [从零基础到掌握 AI Agent 开发与部署的系统学习路径 — CSDN](https://adg.csdn.net/6a5b3914662f9a54cb908f7c.html)
- [ForceInjection/AI-fundamentals — 2026 Agent 学习路线](https://github.com/ForceInjection/AI-fundamentals/blob/main/08_agentic_system/agent_course_hub/2026-agent-learning-roadmap-blog.md)
