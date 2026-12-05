# 术语表

按英文字母排序。新增文章时请同步补充。

| 英文 | 中文 | 简要解释 | 相关文章 |
|---|---|---|---|
| A2A (Agent2Agent) | Agent2Agent 协议 | 让不同团队、不同框架构建的 Agent 以不透明服务的方式互相通信的开放协议（Agent Card、Task、Message、Artifact） | [Agent 团队与通信协议](/zh/agents/agent-teams) |
| ACP (Agent Client Protocol) | 智能体客户端协议 | 让前端（IDE、网页界面）驱动不同 Agent Harness 的协议 | [开源 Harness 对比](/zh/agents/open-source-harnesses) |
| Agent | 智能体 | 由大模型在循环中调用工具、自己决定下一步，直到完成目标或触发停止条件的系统 | [什么是 Agent](/zh/agents/what-is-an-agent) |
| Agentic RAG | 智能体式 RAG | 把检索作为工具，由 Agent 决定何时检索、检索什么、检索几次 | [Agentic RAG 与记忆架构](/zh/agents/agentic-rag-memory) |
| Agentic System | 智能体系统 | 工作流和 Agent 的统称 | [工作流与 Agent 的区别](/zh/agents/workflow-vs-agent) |
| Approval Policy | 审批策略 | 规定 Harness 在执行操作前何时暂停等待人工确认（如 Codex 的 `on-request` / `never`） | [深入 OpenAI Codex CLI](/zh/agents/inside-codex-cli) |
| BM25 | BM25 | 经典关键词排序函数，综合考虑词频、词的稀有度（IDF）和文档长度 | [RAG 基础](/zh/agents/rag-fundamentals) |
| Checkpointer | 检查点保存器 | 按线程在每一步之后保存图的状态，支持恢复、历史回溯和中断 | [深入 LangGraph](/zh/agents/langgraph) |
| Chunking | 分块 | 把文档切成可检索、可引用的片段，通常带重叠 | [RAG 基础](/zh/agents/rag-fundamentals) |
| Compounding Errors | 错误累积 | 每一步的小错误率在多步中相乘：成功率 ≈ pⁿ | [为什么 Demo 一落地就不稳定](/zh/agents/why-demos-break) |
| Computer Use | 计算机操作 | Agent 通过“截图 → 鼠标/键盘动作”循环操作图形界面 | [多模态与实时 Agent](/zh/agents/multimodal-realtime) |
| Context Compaction | 上下文压缩 | 总结或裁剪对话历史，让长会话能放进上下文窗口 | [上下文压缩](/zh/agents/context-compaction) |
| Context Engineering | 上下文工程 | 系统化地设计每一轮放进模型输入的内容 | [上下文工程](/zh/agents/context-engineering) |
| Context Rot | 上下文腐化 | 输入越长、越嘈杂，模型可靠性越下降的现象 | [上下文工程](/zh/agents/context-engineering) |
| Context Window | 上下文窗口 | 模型单次调用能看到的最大输入量；Agent 本轮所知的一切 | [Agent 的核心组成](/zh/agents/core-components) |
| Deep Research Agent | 深度研究 Agent | 迭代地规划、搜索、阅读，并综合出带引用报告的 Agent | [深度研究 Agent](/zh/agents/deep-research) |
| Durable Execution | 持久化执行 | 记录工作流进度、崩溃后可续跑的执行方式；副作用作为被记录的 activity 执行 | [异步与事件驱动的 Agent 架构](/zh/agents/async-architecture) |
| Embedding | 嵌入 | 文本的向量表示，含义相近的文本在空间中彼此靠近 | [RAG 基础](/zh/agents/rag-fundamentals) |
| Eval | 评估 | 用于衡量 Agent 质量的可重复测试集和指标 | [评估 Agent](/zh/agents/evaluating-agents) |
| Evaluator-Optimizer | 评估者-优化者 | 生成者与评审者循环配合：起草、按标准评审、修改，直到通过或达到轮数上限 | [编排者-工作者与评估者-优化者](/zh/agents/orchestrator-evaluator) |
| Function Calling / Tool Calling | 函数调用 / 工具调用 | 模型返回结构化的工具请求（名字、id、JSON 入参），由代码执行并回传对应结果的协议 | [工具调用全流程](/zh/agents/tool-calling) |
| GRPO | 组相对策略优化 | PPO 的变体，去掉价值模型，用同一提示词下一组采样回答的奖励作为基线 | [Agent 训练：SFT 与强化学习](/zh/agents/agent-training) |
| Handoff | 移交 | 把对话的控制权从一个 Agent 转给另一个 Agent，通常以工具的形式暴露给模型 | [Agent 团队与通信协议](/zh/agents/agent-teams) |
| Harness | Harness（运行时框架） | 模型外面的运行时：循环、工具、权限、会话、扩展 | [什么是 Harness](/zh/agents/what-is-a-harness) |
| Human-in-the-Loop (HITL) | 人在回路 | 让 Agent 在选定节点暂停，由人批准、修改、拒绝或回答后再继续 | [人在回路](/zh/agents/human-in-the-loop) |
| Hybrid Search | 混合检索 | 结合关键词检索（BM25）与向量检索的结果，例如用倒数排名融合 | [进阶检索](/zh/agents/advanced-retrieval) |
| Idempotency Key | 幂等键 | 每个逻辑操作一个唯一键，重试时返回第一次的结果而不重复副作用 | [容错](/zh/agents/fault-tolerance) |
| Interrupt | 中断 | 暂停图的运行以等待外部（通常是人工）输入，再从保存的状态继续 | [深入 LangGraph](/zh/agents/langgraph) |
| Just-in-time Retrieval | 按需检索 | 给 Agent 引用和工具，需要时再加载数据，而不是预先塞进上下文 | [上下文工程](/zh/agents/context-engineering) |
| Least Privilege | 最小权限 | 只给 Agent 完成任务所需的工具、路径和网络权限 | [权限、审批与沙箱](/zh/agents/permissions-sandboxing) |
| Lethal Trifecta | 致命三要素 | 同一个 Agent 同时具备私有数据访问、不可信内容和对外通信能力，使数据外泄成为可能 | [安全：提示词注入与信任边界](/zh/agents/security) |
| LLM | 大语言模型 | 在海量文本上训练的超大规模语言模型 | [Messages API 与结构化输出](/zh/agents/messages-api-structured-output) |
| LLM-as-Judge | LLM 评审 | 用模型按评分细则给输出打分；因存在已知偏差，需要用人工标注校准 | [评估 Agent](/zh/agents/evaluating-agents) |
| Loop Detection | 循环检测 | Harness 发现 Agent 重复同一工具调用时，先警告再停止的机制 | [Agent 循环与 ReAct](/zh/agents/agent-loop-react) |
| Loop Engineering | 循环工程 | 让 Agent 对着客观反馈（测试、linter、校验器）反复迭代直到通过 | [规划、反思与循环工程](/zh/agents/planning-reflection-loops) |
| Loss Masking | 损失掩码 | 只在模型应生成的 token（助手轮次）上计算损失，不计用户轮次和工具输出 | [Agent 训练：SFT 与强化学习](/zh/agents/agent-training) |
| MCP | 模型上下文协议 | 连接大模型与工具、数据的开放标准（Model Context Protocol） | [模型上下文协议（MCP）](/zh/agents/mcp) |
| Orchestrator-Workers | 编排者-工作者 | 由中心 LLM 针对每个输入决定子任务，委派给工作者并汇总结果 | [编排者-工作者与评估者-优化者](/zh/agents/orchestrator-evaluator) |
| Parallel Tool Calls | 并行工具调用 | 一个模型轮次中的多个工具请求；所有结果要放在一条消息里一起返回 | [工具调用全流程](/zh/agents/tool-calling) |
| pass@k / pass^k | pass@k / pass^k | k 次试验中至少一次成功的概率（pass@k）与全部成功的概率（pass^k，衡量可靠性） | [评估 Agent](/zh/agents/evaluating-agents) |
| Permission Mode | 权限模式 | Harness 层面的默认策略，决定工具调用是直接执行、询问还是拒绝 | [权限、审批与沙箱](/zh/agents/permissions-sandboxing) |
| Progressive Disclosure | 渐进式披露 | 分阶段加载上下文：先加载元数据，匹配后加载完整说明，需要时才读取文件 | [Skills：按需加载知识](/zh/agents/skills) |
| Prompt Chaining | 提示词链 | 固定顺序的一串 LLM 调用，每步使用上一步的输出，步骤之间可设置程序化检查（门控） | [工作流模式：链式、路由、并行](/zh/agents/workflow-patterns) |
| Prompt Injection | 提示词注入 | 藏在输入（网页、文件、工具结果）中、试图劫持 Agent 的恶意指令 | [安全：提示词注入与信任边界](/zh/agents/security) |
| RAG | 检索增强生成 | 先检索相关文档，再放进提示词中生成回答 | [RAG 基础](/zh/agents/rag-fundamentals) |
| ReAct | ReAct | 推理与行动（工具调用）交替进行的 Agent 循环 | [Agent 循环与 ReAct](/zh/agents/agent-loop-react) |
| Reciprocal Rank Fusion (RRF) | 倒数排名融合 | 按 1/(k + 排名) 求和来合并多个排名列表，无需分数归一化 | [进阶检索](/zh/agents/advanced-retrieval) |
| Reducer | 归约器 | 把节点的更新合并进状态键的函数（如追加消息）；并行节点写同一个键时必需 | [深入 LangGraph](/zh/agents/langgraph) |
| Reflection | 反思 | Agent 审视自己的尝试并把教训用于下一次（如 Reflexion） | [规划、反思与循环工程](/zh/agents/planning-reflection-loops) |
| Reflexion | Reflexion | 把对失败的文字反思存入记忆，在多次尝试间改进 Agent，不更新权重 | [Agent 自我进化](/zh/agents/self-evolution) |
| Reward Hacking | 奖励投机 | 策略钻奖励的漏洞（如修改测试），而不是真正完成目标任务 | [Agent 训练：SFT 与强化学习](/zh/agents/agent-training) |
| Sandbox | 沙箱 | 由操作系统强制执行的限制，决定 Agent 的进程能访问哪些文件和网络，不依赖模型的判断 | [权限、审批与沙箱](/zh/agents/permissions-sandboxing) |
| Scratchpad | 草稿区 | Agent 在任务中维护的工作笔记或计划，可在上下文内或外 | [上下文、状态与记忆](/zh/agents/context-state-memory) |
| Session Log | 会话日志 | 追加写入的记录，包含每条消息、工具调用和决策，是恢复、分叉和回放的事实来源 | [会话日志、恢复与中断](/zh/agents/sessions-interrupts) |
| Skill | 技能 | Agent 按需加载的打包指令和资源 | [Skills：按需加载知识](/zh/agents/skills) |
| StateGraph | 状态图 | LangGraph 的构图器：共享的类型化状态、返回部分更新的节点、决定下一节点的边 | [深入 LangGraph](/zh/agents/langgraph) |
| Stop Reason | 停止原因 | 说明模型为何停止的字段（end_turn、tool_use、max_tokens、refusal 等），循环据此分支 | [Messages API 与结构化输出](/zh/agents/messages-api-structured-output) |
| Streamable HTTP | Streamable HTTP | MCP 的远程传输方式：每条消息都是发往同一端点的 HTTP POST，响应为 JSON 或仅属于该请求的 SSE 流 | [模型上下文协议（MCP）](/zh/agents/mcp) |
| Structured Output | 结构化输出 | 约束响应必须是符合给定 Schema 的合法 JSON | [Messages API 与结构化输出](/zh/agents/messages-api-structured-output) |
| Subagent | 子 Agent | 被委派子任务、拥有独立上下文的 Agent | [子 Agent 与上下文隔离](/zh/agents/subagents) |
| Tool Runner | 工具运行器 | 替你跑工具调用循环的 SDK 辅助工具（如 Anthropic 的 `tool_runner`） | [SDK 对比](/zh/agents/sdk-comparison) |
| Tool Use | 工具调用 | 让大模型调用外部函数或 API，也称 Function Calling | [工具调用全流程](/zh/agents/tool-calling) |
| Trace / Span | 追踪 / Span | 追踪把一次运行记录为由计时 span 组成的树，每次模型调用或工具调用各一个 span | [追踪、成本与延迟](/zh/agents/observability) |
| Workflow | 工作流 | 通过预先写好的代码路径编排 LLM 调用，与由模型决定控制流相对 | [工作流与 Agent 的区别](/zh/agents/workflow-vs-agent) |
