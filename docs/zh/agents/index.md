# 按阶段的文章

文章按照[学习路线](/zh/roadmap)组织，每个阶段都配有实践项目。未勾选的是计划中的文章——[欢迎参与](/zh/guide/contributing)。

## 阶段 1 · 核心概念

- [x] [什么是 Agent](./what-is-an-agent)
- [x] [工作流（Workflow）与 Agent 的区别](./workflow-vs-agent)
- [x] [核心组成：Agent = LLM + Context + Tools](./core-components)
- [x] [为什么 Agent Demo 一落地就不稳定](./why-demos-break)

## 阶段 2 · LLM API 与工具调用

- [ ] Messages API 与结构化输出
- [ ] 完整的工具调用流程——项目：`02-tool-calling-loop`
- [ ] 写出模型能用好的工具
- [ ] SDK 对比：Anthropic、OpenAI Agents SDK、Google genai

## 阶段 3 · 单 Agent：循环、上下文与记忆

- [ ] Agent 循环与 ReAct——项目：`03-react-agent`
- [ ] 上下文、状态与记忆
- [ ] 上下文工程（Context Engineering）
- [ ] 上下文压缩（Context Compaction）
- [ ] 规划、反思与循环工程

## 阶段 4 · RAG 与知识

- [ ] RAG 基础——项目：`04-rag-pipeline`
- [ ] 高级检索：混合检索、上下文检索、GraphRAG
- [ ] Agentic RAG 与记忆架构

## 阶段 5 · 工具生态与框架

- [ ] MCP（Model Context Protocol）——项目：`05-mcp-server`
- [ ] Skills：按需加载知识
- [ ] 深入 LangGraph——项目：`05-langgraph-basics`
- [ ] 框架调研与选型

## 阶段 6 · 多 Agent 与设计模式

- [ ] 单 Agent 与多 Agent 的边界
- [ ] 工作流模式：提示词链、路由、并行
- [ ] 编排者-执行者与评估者-优化者——项目：`06-research-assistant`
- [ ] 子 Agent 与上下文隔离
- [ ] Agent 团队与通信协议
- [ ] 人工介入（Human-in-the-loop）

## 阶段 7 · Coding Agent 与 Harness 剖析

- [ ] 什么是 Harness
- [ ] 剖析 Claude Code
- [ ] 剖析 OpenAI Codex CLI
- [ ] 开源 Harness 对比
- [ ] 权限、审批与沙箱
- [ ] 会话日志、恢复与插话——项目：`07-mini-coding-agent`

## 阶段 8 · 生产化：评估、安全、基础设施

- [ ] Agent 评估——项目：`08-agent-evals`
- [ ] 评估驱动开发
- [ ] 链路追踪、成本与延迟
- [ ] 安全：提示词注入与信任边界
- [ ] 容错
- [ ] 异步与事件驱动的 Agent 架构

## 阶段 9 · 进阶专题（选学）

- [ ] 多模态与实时交互 Agent
- [ ] Agent 自进化
- [ ] Agent 训练：SFT 与强化学习
- [ ] Deep Research Agent

## 毕业项目

- [ ] 毕业项目指南
