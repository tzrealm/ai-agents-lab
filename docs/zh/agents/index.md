# 按阶段的文章

文章按照[学习路线](/zh/roadmap)组织，每个阶段都配有实践项目。[欢迎参与](/zh/guide/contributing)。

## 阶段 1 · 核心概念

- [x] [什么是 Agent](./what-is-an-agent)
- [x] [工作流（Workflow）与 Agent 的区别](./workflow-vs-agent)
- [x] [核心组成：Agent = LLM + Context + Tools](./core-components)
- [x] [为什么 Agent Demo 一落地就不稳定](./why-demos-break)

## 阶段 2 · LLM API 与工具调用

- [x] [Messages API 与结构化输出](./messages-api-structured-output)
- [x] [完整的工具调用流程](./tool-calling)——项目：[`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop)
- [x] [写出模型能用好的工具](./tool-design)
- [x] [SDK 对比：Anthropic、OpenAI Agents SDK、Google genai](./sdk-comparison)

## 阶段 3 · 单 Agent：循环、上下文与记忆

- [x] [Agent 循环与 ReAct](./agent-loop-react)——项目：[`03-react-agent`](/zh/projects/03-react-agent)
- [x] [上下文、状态与记忆](./context-state-memory)
- [x] [上下文工程（Context Engineering）](./context-engineering)
- [x] [上下文压缩（Context Compaction）](./context-compaction)
- [x] [规划、反思与循环工程](./planning-reflection-loops)

## 阶段 4 · RAG 与知识

- [x] [RAG 基础](./rag-fundamentals)——项目：[`04-rag-pipeline`](/zh/projects/04-rag-pipeline)
- [x] [高级检索：混合检索、上下文检索、GraphRAG](./advanced-retrieval)
- [x] [Agentic RAG 与记忆架构](./agentic-rag-memory)

## 阶段 5 · 工具生态与框架

- [x] [MCP（Model Context Protocol）](./mcp)——项目：[`05-mcp-server`](/zh/projects/05-mcp-server)
- [x] [Skills：按需加载知识](./skills)
- [x] [深入 LangGraph](./langgraph)——项目：[`05-langgraph-basics`](/zh/projects/05-langgraph-basics)
- [x] [框架调研与选型](./framework-survey)

## 阶段 6 · 多 Agent 与设计模式

- [x] [单 Agent 与多 Agent 的边界](./single-vs-multi-agent)
- [x] [工作流模式：提示词链、路由、并行](./workflow-patterns)
- [x] [编排者-执行者与评估者-优化者](./orchestrator-evaluator)——项目：[`06-research-assistant`](/zh/projects/06-research-assistant)
- [x] [子 Agent 与上下文隔离](./subagents)
- [x] [Agent 团队与通信协议](./agent-teams)
- [x] [人工介入（Human-in-the-loop）](./human-in-the-loop)

## 阶段 7 · Coding Agent 与 Harness 剖析

- [x] [什么是 Harness](./what-is-a-harness)
- [x] [剖析 Claude Code](./inside-claude-code)
- [x] [剖析 OpenAI Codex CLI](./inside-codex-cli)
- [x] [开源 Harness 对比](./open-source-harnesses)
- [x] [权限、审批与沙箱](./permissions-sandboxing)
- [x] [会话日志、恢复与插话](./sessions-interrupts)——项目：[`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent)

## 阶段 8 · 生产化：评估、安全、基础设施

- [x] [Agent 评估](./evaluating-agents)——项目：[`08-agent-evals`](/zh/projects/08-agent-evals)
- [x] [评估驱动开发](./eval-driven-development)
- [x] [链路追踪、成本与延迟](./observability)
- [x] [安全：提示词注入与信任边界](./security)
- [x] [容错](./fault-tolerance)
- [x] [异步与事件驱动的 Agent 架构](./async-architecture)

## 阶段 9 · 进阶专题（选学）

- [x] [多模态与实时交互 Agent](./multimodal-realtime)
- [x] [Agent 自进化](./self-evolution)
- [x] [Agent 训练：SFT 与强化学习](./agent-training)
- [x] [Deep Research Agent](./deep-research)

## 毕业项目

- [x] [毕业项目指南](./capstone)
