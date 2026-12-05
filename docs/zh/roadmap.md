# AI Agent 学习路线

> **一句话总结**：Agent = LLM + Context + Tools。先掌握核心循环，再学上下文与记忆，然后是工具生态与框架、多 Agent 系统，接着拆解真实的 Coding Agent，最后做到可上线。进阶专题和毕业项目放在最后。

::: info 关于本路线
整理于 2026 年 12 月，参考了公开的学习路线、课程和教程体系，主要包括 [Zero2Agent](https://onefly.top/zero2Agent/learn-agent-basic/index.html)、Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)、[Hugging Face Agents Course](https://huggingface.co/learn/agents-course) 和 [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners)（见[参考资料](#参考资料)）。时长仅供参考。
:::

## 前置要求

构建 Agent **不需要**机器学习背景（梯度下降、Transformer 内部原理等）。你需要的是：

- 能熟练写 Python（或 TypeScript），会调用 HTTP API
- 用过 ChatGPT、Claude、Cursor 这类工具
- 大致知道 token 和上下文窗口是什么——其余的在阶段 2 补齐

## 总览

```mermaid
flowchart TD
    S1[1. 核心概念] --> S2[2. LLM API<br/>与工具调用]
    S2 --> S3[3. 单 Agent<br/>循环、上下文<br/>与记忆]
    S3 --> S4[4. RAG 与知识]
    S3 --> S5[5. 工具生态与框架]
    S4 --> S6[6. 多 Agent<br/>与设计模式]
    S5 --> S6
    S6 --> S7[7. Coding Agent<br/>与 Harness 剖析]
    S7 --> S8[8. 生产化<br/>评估、安全<br/>基础设施]
    S8 --> S9[9. 进阶专题 - 选学]
    S8 --> C[毕业项目]
```

| 阶段 | 主题 | 实践项目 | 参考时长 |
|---|---|---|---|
| 1 | 核心概念 | — | 1 周 |
| 2 | LLM API 与工具调用 | [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) | 1–2 周 |
| 3 | 单 Agent：循环、上下文与记忆 | [`03-react-agent`](/zh/projects/03-react-agent) | 2–3 周 |
| 4 | RAG 与知识 | [`04-rag-pipeline`](/zh/projects/04-rag-pipeline) | 2 周 |
| 5 | 工具生态与框架 | [`05-mcp-server`](/zh/projects/05-mcp-server)、[`05-langgraph-basics`](/zh/projects/05-langgraph-basics) | 3 周 |
| 6 | 多 Agent 与设计模式 | [`06-research-assistant`](/zh/projects/06-research-assistant) | 2–3 周 |
| 7 | Coding Agent 与 Harness 剖析 | [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) | 3–4 周 |
| 8 | 生产化：评估、安全、基础设施 | [`08-agent-evals`](/zh/projects/08-agent-evals) | 2–3 周 |
| 9 | 进阶专题（选学） | 任选一个 | 持续 |
| ★ | 毕业项目 | `capstone-*` | 4 周以上 |

## 阶段 1 · 核心概念

写代码之前，先建立正确的认知。

- 什么是 Agent：在循环中自己决定下一步行动、直到完成目标的大模型
- **工作流（Workflow）与 Agent 的区别**：预先写好的代码路径 vs 由模型决定控制流——各自适合什么场景
- 核心组成：模型、上下文（指令、历史、检索到的数据）、工具、状态、控制循环——*Agent = LLM + Context + Tools*
- 为什么很多 Agent Demo 一落地就不稳定：错误累积、无限循环、上下文漂移、脆弱的工具约定
- 什么时候**不该**做 Agent

## 阶段 2 · LLM API 与工具调用

所有 Agent 都由这些基本构件组成。

- Messages API：角色、系统提示词（System Prompt）、多轮对话、token 限制、采样参数
- **结构化输出（Structured Output）**：JSON Schema 与类型化响应
- 完整的**工具调用（Tool Calling）**流程：定义工具 → 模型发起调用 → 执行 → 返回结果 → 模型继续
- 流式事件、并行工具调用、工具结果与调用的对应关系
- 面向工具的提示词工程：写出模型真正能用好的工具名、描述和参数说明
- SDK 对比：Anthropic SDK（Messages API + Tool Use）、OpenAI Agents SDK（Agent、Tool、Handoff）、Google genai SDK

**项目 — [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop)**：完整的工具调用循环，测试用确定性的假模型（不需要 API key），也可切换到真实模型。

## 阶段 3 · 单 Agent：循环、上下文与记忆

- **Agent 循环 / ReAct**：推理 → 行动 → 观察 → 重复；停止条件与迭代上限
- **上下文、状态与记忆（Context、State、Memory）**：每一轮放进上下文窗口的是什么、跨轮次保留什么、跨会话保留什么
- **上下文工程（Context Engineering）**：系统化地设计模型输入——指令、工具结果、检索知识，以及该舍弃什么
- **上下文压缩（Context Compaction）**：总结和裁剪历史，支撑长会话
- **规划（Planning）**：显式任务清单（如 todo 工具），让 Agent 不迷路
- **反思（Reflection）**与自我纠错
- **循环工程（Loop Engineering）**：让 Agent 根据反馈（测试、lint、校验器）不断迭代直到正确
- 错误处理：工具失败、重试与恢复

**项目 — [`03-react-agent`](/zh/projects/03-react-agent)**：纯 Python 从零实现 ReAct Agent，包含 todo 规划、短期记忆和上下文压缩。

## 阶段 4 · RAG 与知识

- RAG 解决什么问题（以及哪些问题该交给规划和反思）
- 基础流程：切块 → 嵌入（Embedding）→ 向量检索 → 重排序（Rerank）→ 带引用的生成
- 高级检索：混合检索（关键词 + 向量）、上下文检索（Contextual Retrieval）、GraphRAG
- Agentic RAG：让 Agent 自己决定何时检索、检索什么
- 记忆架构：情景记忆与语义记忆、长期记忆存储

**项目 — [`04-rag-pipeline`](/zh/projects/04-rag-pipeline)**：对本站文档做检索问答，再升级为 Agentic 检索。

## 阶段 5 · 工具生态与框架

- **MCP（Model Context Protocol）**：server、client、tools、resources、prompts；传输方式；审批边界
- **Skills**：按需加载领域知识和指令，而不是把上下文塞满
- 深入 **LangGraph**：State、Node、Graph 三件套；顺序图；条件分支；并行 Fan-out / Fan-in；提示词链；检查点
- 框架调研——了解有哪些、为什么存在，**深入学一个**：

| 框架 | 语言 | 定位 |
|---|---|---|
| LangChain / LangGraph | Python、TS | 使用最广；LangGraph 用于有状态图 |
| OpenAI Agents SDK | Python、TS | 轻量的 Agent、Tool、Handoff |
| Claude Agent SDK | Python、TS | Claude Code 背后的 harness，以库的形式提供 |
| Google ADK | Python、Java | Google 官方 Agent 开发套件 |
| AutoGen / Microsoft Agent Framework | Python、.NET | 多 Agent 对话 |
| Semantic Kernel | C#、Python、Java | 微软的企业级 AI SDK |
| CrewAI | Python | 基于角色的多 Agent 团队 |
| smolagents | Python | 极简，以写代码的方式行动 |
| Mastra | TypeScript | TypeScript 原生 Agent 框架 |
| Vercel AI SDK | TypeScript | 全栈 AI 应用 |
| AgentScope | Python | 阿里的多 Agent 框架 |
| Eino | Go | 字节跳动的 Go 语言 Agent 框架 |

- 用框架 vs 不用框架：得到什么、失去什么

**项目 — [`05-mcp-server`](/zh/projects/05-mcp-server)**（一个暴露几个实用工具的 MCP server）**和 [`05-langgraph-basics`](/zh/projects/05-langgraph-basics)**（用 LangGraph 重写阶段 3 的 Agent）。

## 阶段 6 · 多 Agent 与设计模式

- 单 Agent 与多 Agent 的边界：什么时候拆分才真的有帮助
- 工作流模式：提示词链、路由、并行
- **编排者-执行者（Orchestrator-Workers）**与**评估者-优化者（Evaluator-Optimizer）**
- **子 Agent（Subagent）**与上下文隔离：通过委派让主 Agent 的上下文保持干净
- Agent 之间的交接（Handoff）
- Agent 团队：共享任务板、结构化通信协议、自组织团队
- 并行 Agent 的隔离（例如每个 Agent 一个 git worktree）
- 人工介入（Human-in-the-loop）：审批与中断

**项目 — [`06-research-assistant`](/zh/projects/06-research-assistant)**：编排者负责规划，并行派出多个研究子 Agent，再经评估者合并结果。

## 阶段 7 · Coding Agent 与 Harness 剖析

Coding Agent 是目前落地最成功的 Agent 形态。拆解它，就能学到生产级 Agent 的设计。

- 什么是 **Harness**：模型外面的运行时——循环、工具、权限、会话、扩展
- 案例对比——看真实的 harness 如何解决同样的问题：
  - **Claude Code**：Agent 循环、工具调用、todo 规划、子 Agent、Skills、上下文压缩、任务系统、后台任务、Agent 团队、worktree 隔离、hooks
  - **OpenAI Codex CLI**：分层配置、审批策略、平台原生沙箱、MCP 集成、SDK
  - 其他开源 harness（如 Pi、OpenClaw、DeepSeek Harness）：多模型适配层、插件/扩展体系、事件流
- 共性设计问题：
  - 工具管线：为什么"能力"不等于"权限"
  - 权限与审批模式；沙箱与系统隔离
  - 会话日志即事实源；会话恢复与分叉
  - 任务进行中如何处理用户插话
  - 运行时形态：一套运行时同时服务 CLI、IDE 和 Web
- 在日常开发中用好 Coding Agent

**项目 — [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent)**：一个最小的 Coding Agent，包含文件和 shell 工具、权限闸门、会话日志和上下文压缩。

## 阶段 8 · 生产化：评估、安全、基础设施

- **评估（Evals）**：构建评估集、任务成功率指标、LLM-as-judge、回归测试
- **评估驱动开发**：用评估结果驱动提示词、工具和工作流的迭代
- 可观测性：链路追踪（Tracing）、成本与延迟监控
- **安全**：提示词注入（Prompt Injection）、把信任边界放在模型之外、最小权限工具、沙箱、密钥管理
- 容错：超时、重试、幂等工具、降级方案
- Agent 基础设施：从 harness 到生产环境——异步与事件驱动架构、队列、长时间运行的任务、部署

**项目 — [`08-agent-evals`](/zh/projects/08-agent-evals)**：为一个被测的小 Agent 搭建评估框架：YAML 评估集、结果/轨迹/LLM 评审评分器、pass@k 与 pass^k、JSONL 追踪，以及 CI 回归门禁。

## 阶段 9 · 进阶专题（选学）

按需选择：

- **多模态与实时交互 Agent**：视觉、语音 Agent、Computer Use
- **Agent 自进化**：不改权重也能持续变强——积累技能、记忆和提示词优化
- **Agent 训练**：基于 Agent 轨迹的 SFT（Loss Mask）、Agent 强化学习（PPO 与 GRPO 对比）、数据配比、训练环境与沙箱、从训练到部署
- **Deep Research Agent**

## 毕业项目

把所学整合成一个端到端的 Agent 产品。建议的里程碑：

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
| 提示词链 | 把任务拆成固定的顺序步骤 | 任务能清晰地拆成几步 |
| 路由 | 先对输入分类，再交给专门的处理逻辑 | 不同类型的输入需要不同处理 |
| 并行 | 固定的子任务并发执行，或同一任务跑多次投票 | 子任务互相独立，或需要更高置信度 |
| 编排者-执行者 | 中心模型动态拆解任务并分派给执行者 | 子任务无法事先确定 |
| 评估者-优化者 | 一个负责生成，另一个负责评审，循环改进 | 有清晰的评估标准，且迭代能带来可衡量的提升 |

::: tip 先从简单开始
一次写好提示词、带上工具的 LLM 调用往往就够了。只有在简单方案明显不够用时，才升级到工作流，再升级到自主 Agent。
:::

## 推荐资源

| 资源 | 说明 |
|---|---|
| [Anthropic — Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) | 讲设计模式的经典文章，**建议第一篇读** |
| [Zero2Agent](https://onefly.top/zero2Agent/learn-agent-basic/index.html) | 中文教程，13 个模块：基础、LangGraph、SDK、框架调研、Harness 深度剖析（Claude Code、Codex CLI、Pi、DeepSeek Harness）、训练和毕业项目 |
| [Hugging Face AI Agents Course](https://huggingface.co/learn/agents-course) | smolagents、LlamaIndex、LangGraph；证书免费 |
| [Microsoft AI Agents for Beginners](https://microsoft.github.io/ai-agents-for-beginners) | 相互独立的课程，配可运行代码，有中文翻译 |
| DeepLearning.AI — *Agentic AI*、*AI Agents in LangGraph* | 可免费旁听，证书收费 |
| Anthropic Academy（MCP 相关课程） | 免费，约 90 分钟上手 MCP |

## 讨论问题

- 什么时候固定的工作流比自主 Agent 更合适？
- 哪些内容应该放进上下文窗口，哪些应该按需检索？
- 为什么工具的"能力"不应该直接等同于"权限"？
- 让 Agent 操作真实系统之前，最少需要评估和监控哪些东西？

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
