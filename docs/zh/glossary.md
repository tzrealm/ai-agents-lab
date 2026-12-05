# 术语表

按英文字母排序。新增文章时请同步补充。

| 英文 | 中文 | 简要解释 | 相关文章 |
|---|---|---|---|
| Agent | 智能体 | 在循环中自己决定下一步行动、直到完成目标的大模型 | [什么是 Agent](/zh/agents/what-is-an-agent) |
| Agentic System | 智能体系统 | 工作流和 Agent 的统称 | [工作流与 Agent 的区别](/zh/agents/workflow-vs-agent) |
| Compounding Errors | 错误累积 | 每一步的小错误率在多步中相乘：成功率 ≈ pⁿ | [为什么 Demo 一落地就不稳定](/zh/agents/why-demos-break) |
| Context Compaction | 上下文压缩 | 总结或裁剪对话历史，让长会话能放进上下文窗口 | [学习路线](/zh/roadmap) |
| Context Engineering | 上下文工程 | 系统化地设计每一轮放进模型输入的内容 | [学习路线](/zh/roadmap) |
| Context Window | 上下文窗口 | 模型单次调用能看到的最大输入量；Agent 本轮所知的一切 | [Agent 的核心组成](/zh/agents/core-components) |
| Eval | 评估 | 用于衡量 Agent 质量的可重复测试集和指标 | [学习路线](/zh/roadmap) |
| Harness | Harness（运行时框架） | 模型外面的运行时：循环、工具、权限、会话、扩展 | [Agent 的核心组成](/zh/agents/core-components) |
| LLM | 大语言模型 | 在海量文本上训练的超大规模语言模型 | [学习路线](/zh/roadmap) |
| MCP | 模型上下文协议 | 连接大模型与工具、数据的开放标准（Model Context Protocol） | [学习路线](/zh/roadmap) |
| Prompt Injection | 提示词注入 | 藏在输入（网页、文件、工具结果）中、试图劫持 Agent 的恶意指令 | [为什么 Demo 一落地就不稳定](/zh/agents/why-demos-break) |
| RAG | 检索增强生成 | 先检索相关文档，再放进提示词中生成回答 | [学习路线](/zh/roadmap) |
| ReAct | ReAct | 推理与行动（工具调用）交替进行的 Agent 循环 | [什么是 Agent](/zh/agents/what-is-an-agent) |
| Skill | 技能 | Agent 按需加载的打包指令和资源 | [学习路线](/zh/roadmap) |
| Subagent | 子 Agent | 被委派子任务、拥有独立上下文的 Agent | [学习路线](/zh/roadmap) |
| Tool Use | 工具调用 | 让大模型调用外部函数或 API，也称 Function Calling | [学习路线](/zh/roadmap) |
| Workflow | 工作流 | 通过预先写好的代码路径编排 LLM 调用，与由模型决定控制流相对 | [工作流与 Agent 的区别](/zh/agents/workflow-vs-agent) |
