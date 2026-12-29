# 术语表

按英文字母排序。新增文章时，请把新术语也补进来。

| 英文 | 中文 | 简要解释 | 相关文章 |
|---|---|---|---|
| A2A (Agent2Agent) | Agent2Agent 协议 | 让不同团队、不同框架做的 Agent 互相通信的开放协议，双方不需要了解对方的内部实现（Agent Card、Task、Message、Artifact） | [Agent 团队与通信协议](/zh/agents/agent-teams) |
| ACP (Agent Client Protocol) | Agent 客户端协议 | 让前端（IDE、网页界面）用同一种方式连接不同 Agent Harness 的协议 | [开源 Harness 对比](/zh/agents/open-source-harnesses) |
| Agent | Agent（智能体） | 由大模型在循环中调用工具、自己决定下一步，直到完成目标或触发停止条件的系统 | [什么是 Agent](/zh/agents/what-is-an-agent) |
| Agentic RAG | Agentic RAG（由 Agent 主导的 RAG） | 把检索做成工具，由 Agent 决定什么时候查、查什么、查几次 | [Agentic RAG 与记忆架构](/zh/agents/agentic-rag-memory) |
| Agentic System | Agent 类系统 | 工作流和 Agent 的统称 | [工作流与 Agent 的区别](/zh/agents/workflow-vs-agent) |
| Approval Policy | 审批策略 | 规定 Harness 在哪些情况下要先停下来，等人确认后再执行操作（如 Codex 的 `on-request` / `never`） | [深入 OpenAI Codex CLI](/zh/agents/inside-codex-cli) |
| BM25 | BM25 | 经典关键词排序函数，综合考虑词频、词的稀有度（IDF）和文档长度 | [RAG 基础](/zh/agents/rag-fundamentals) |
| Checkpointer | 检查点保存器 | 每执行完一步，就按线程保存一次图的状态，用于恢复运行、查看历史和中断 | [深入 LangGraph](/zh/agents/langgraph) |
| Chunking | 分块 | 把文档切成便于检索和引用的小段，相邻的段通常有部分重叠 | [RAG 基础](/zh/agents/rag-fundamentals) |
| Compounding Errors | 错误累积 | 每一步出错的概率很小，但步数多了会越积越大：成功率 ≈ pⁿ | [为什么 Agent Demo 一上线就不稳定](/zh/agents/why-demos-break) |
| Computer Use | 计算机操作 | Agent 通过“截图 → 鼠标/键盘动作”循环操作图形界面 | [多模态与实时 Agent](/zh/agents/multimodal-realtime) |
| Context Compaction | 上下文压缩 | 总结或裁剪对话历史，让长会话也放得进上下文窗口 | [上下文压缩](/zh/agents/context-compaction) |
| Context Engineering | 上下文工程 | 系统地设计每一轮要给模型看什么 | [上下文工程](/zh/agents/context-engineering) |
| Context Rot | 上下文退化 | 输入越长、无关内容越多，模型就越容易出错的现象 | [上下文工程](/zh/agents/context-engineering) |
| Context Window | 上下文窗口 | 模型一次调用最多能看到的内容；这一轮里 Agent 知道的全部信息都在其中 | [Agent 的核心组成](/zh/agents/core-components) |
| Deep Research Agent | 深度研究 Agent | 反复规划、搜索、阅读，最后写出带引用的报告的 Agent | [深度研究 Agent](/zh/agents/deep-research) |
| Durable Execution | 持久化执行 | 边执行边记录工作流进度，崩溃后可以接着跑；有副作用的操作放在 activity 里执行，结果会记录下来 | [异步与事件驱动的 Agent 架构](/zh/agents/async-architecture) |
| Embedding | 嵌入 | 用一串数字（向量）表示文本，意思相近的文本，向量也离得近 | [RAG 基础](/zh/agents/rag-fundamentals) |
| Eval | 评估 | 用来衡量 Agent 质量的测试集和指标，可以反复运行 | [评估 Agent](/zh/agents/evaluating-agents) |
| Evaluator-Optimizer | 评估者-优化者 | 一个负责写，一个负责审：起草、按标准评审、修改，反复进行，直到通过或达到轮数上限 | [编排者-执行者与评估者-优化者](/zh/agents/orchestrator-evaluator) |
| Function Calling / Tool Calling | 函数调用 / 工具调用 | 模型返回结构化的工具请求（名字、id、JSON 参数），由代码执行，再把结果传回给模型 | [工具调用全流程](/zh/agents/tool-calling) |
| GRPO | 组相对策略优化 | PPO 的变体，去掉价值模型，对同一个提示词采样一组回答，用这组回答的奖励作为比较基准 | [Agent 训练：SFT 与强化学习](/zh/agents/agent-training) |
| Handoff | 交接 | 把对话的控制权从一个 Agent 转给另一个 Agent，通常做成工具供模型调用 | [Agent 团队与通信协议](/zh/agents/agent-teams) |
| Harness | Harness（运行时框架） | 包在模型外面的运行时，包括循环、工具、权限、会话、扩展 | [什么是 Harness](/zh/agents/what-is-a-harness) |
| Human-in-the-Loop (HITL) | 人工介入 | 让 Agent 在指定的地方停下来，等人批准、修改、拒绝或回答后再继续 | [人工介入](/zh/agents/human-in-the-loop) |
| Hybrid Search | 混合检索 | 把关键词检索（BM25）和向量检索的结果合在一起，例如用倒数排名融合 | [进阶检索](/zh/agents/advanced-retrieval) |
| Idempotency Key | 幂等键 | 给每个操作一个唯一的键，重试时直接返回第一次的结果，不会重复执行（比如不会重复扣款） | [容错](/zh/agents/fault-tolerance) |
| Interrupt | 中断 | 暂停图的运行，等外部（通常是人）给出输入，再从保存的状态继续 | [深入 LangGraph](/zh/agents/langgraph) |
| Just-in-time Retrieval | 按需检索 | 只给 Agent 数据的位置和读取工具，用到时再加载，不提前塞进上下文 | [上下文工程](/zh/agents/context-engineering) |
| Least Privilege | 最小权限 | 只给 Agent 完成任务所需的工具、路径和网络权限 | [权限、审批与沙箱](/zh/agents/permissions-sandboxing) |
| Lethal Trifecta | 致命三要素 | 同一个 Agent 既能读私有数据，又会接触不可信内容，还能对外通信；三者凑齐，数据就可能被偷走 | [安全：提示词注入与信任边界](/zh/agents/security) |
| LLM | 大语言模型 | 用海量文本训练出来的大规模语言模型 | [Messages API 与结构化输出](/zh/agents/messages-api-structured-output) |
| LLM-as-Judge | LLM 评审 | 让模型按评分标准给输出打分；这种方法有已知的偏差，需要用人工标注来校准 | [评估 Agent](/zh/agents/evaluating-agents) |
| Loop Detection | 循环检测 | Harness 发现 Agent 反复发起同样的工具调用时，先警告，再停止 | [Agent 循环与 ReAct](/zh/agents/agent-loop-react) |
| Loop Engineering | 循环工程 | 让 Agent 根据客观反馈（测试、linter、校验器）反复修改，直到通过 | [规划、反思与循环工程](/zh/agents/planning-reflection-loops) |
| Loss Masking | 损失掩码 | 只对该由模型生成的 token（助手的回复）计算损失，不算用户消息和工具输出 | [Agent 训练：SFT 与强化学习](/zh/agents/agent-training) |
| MCP | 模型上下文协议 | 连接大模型与工具、数据的开放标准（Model Context Protocol） | [模型上下文协议（MCP）](/zh/agents/mcp) |
| Orchestrator-Workers | 编排者-执行者 | 由一个中心 LLM 根据每次的输入拆出子任务，分给执行者，再汇总结果 | [编排者-执行者与评估者-优化者](/zh/agents/orchestrator-evaluator) |
| Parallel Tool Calls | 并行工具调用 | 模型在一轮里同时请求多个工具；所有结果要放在一条消息里一起返回 | [工具调用全流程](/zh/agents/tool-calling) |
| pass@k / pass^k | pass@k / pass^k | k 次试验中至少一次成功的概率（pass@k）与全部成功的概率（pass^k，衡量可靠性） | [评估 Agent](/zh/agents/evaluating-agents) |
| Permission Mode | 权限模式 | Harness 的默认策略，决定工具调用是直接执行、先询问还是拒绝 | [权限、审批与沙箱](/zh/agents/permissions-sandboxing) |
| Progressive Disclosure | 渐进式加载 | 分几步加载上下文：先只加载名称和描述等元数据，匹配上了再加载完整说明，需要时才读取文件 | [Skills：按需加载知识](/zh/agents/skills) |
| Prompt Chaining | 提示词链 | 固定顺序的一串 LLM 调用，每一步用上一步的输出，步骤之间可以用代码做检查 | [工作流模式：链式、路由、并行](/zh/agents/workflow-patterns) |
| Prompt Injection | 提示词注入 | 藏在网页、文件、工具结果等输入里的恶意指令，目的是操控 Agent | [安全：提示词注入与信任边界](/zh/agents/security) |
| RAG | 检索增强生成 | 先检索相关文档，再放进提示词中生成回答 | [RAG 基础](/zh/agents/rag-fundamentals) |
| ReAct | ReAct | 推理和行动（工具调用）交替进行的 Agent 循环 | [Agent 循环与 ReAct](/zh/agents/agent-loop-react) |
| Reciprocal Rank Fusion (RRF) | 倒数排名融合 | 把多个排名列表合并成一个：每个结果按 1/(k + 排名) 累加得分，不需要统一各列表的分数尺度 | [进阶检索](/zh/agents/advanced-retrieval) |
| Reducer | 合并函数 | 决定节点的更新怎么合并到状态字段里（如追加消息）；多个并行节点写同一个字段时必须有 | [深入 LangGraph](/zh/agents/langgraph) |
| Reflection | 反思 | Agent 回头检查自己的做法，把教训用到下一次（如 Reflexion） | [规划、反思与循环工程](/zh/agents/planning-reflection-loops) |
| Reflexion | Reflexion | 失败后用文字写下反思并存进记忆，下次尝试时参考，不更新模型权重 | [Agent 自我进化](/zh/agents/self-evolution) |
| Reward Hacking | 奖励作弊 | 模型钻奖励规则的空子（如直接改测试），而没有真正完成任务 | [Agent 训练：SFT 与强化学习](/zh/agents/agent-training) |
| Sandbox | 沙箱 | 由操作系统强制执行的限制，规定 Agent 的进程能访问哪些文件和网络，不靠模型自觉 | [权限、审批与沙箱](/zh/agents/permissions-sandboxing) |
| Scratchpad | 草稿区 | Agent 在任务中随时更新的笔记或计划，可以放在上下文里，也可以放在外面 | [上下文、状态与记忆](/zh/agents/context-state-memory) |
| Session Log | 会话日志 | 只追加的记录，包含每条消息、工具调用和决策；恢复、分叉和回放都以它为准 | [会话日志、恢复与中断](/zh/agents/sessions-interrupts) |
| Skill | 技能 | 打包好的指令和资源，Agent 用到时才加载 | [Skills：按需加载知识](/zh/agents/skills) |
| StateGraph | 状态图 | LangGraph 里用来搭建图的类：所有节点共享一份带类型的状态，节点返回要更新的部分，边决定下一个节点 | [深入 LangGraph](/zh/agents/langgraph) |
| Stop Reason | 停止原因 | 说明模型为什么停下来的字段（end_turn、tool_use、max_tokens、refusal 等），循环根据它决定接下来怎么做 | [Messages API 与结构化输出](/zh/agents/messages-api-structured-output) |
| Streamable HTTP | Streamable HTTP | MCP 的远程传输方式：每条消息都用 HTTP POST 发到同一个地址，返回 JSON，或者只属于这次请求的 SSE 流 | [模型上下文协议（MCP）](/zh/agents/mcp) |
| Structured Output | 结构化输出 | 保证模型返回的是符合指定 Schema 的合法 JSON | [Messages API 与结构化输出](/zh/agents/messages-api-structured-output) |
| Subagent | 子 Agent | 负责某个子任务、有自己独立上下文的 Agent | [子 Agent 与上下文隔离](/zh/agents/subagents) |
| TF-IDF | 词频-逆文档频率 | 一种词权重：词在当前文档里出现得越多、在整个文档库里越少见，权重越高 | [项目：04-rag-pipeline](/zh/projects/04-rag-pipeline) |
| Tool Runner | 工具运行器 | SDK 自带的辅助工具，替你跑工具调用循环（如 Anthropic 的 `tool_runner`） | [SDK 对比](/zh/agents/sdk-comparison) |
| Tool Use | 工具调用 | 让大模型调用外部函数或 API，也称 Function Calling | [工具调用全流程](/zh/agents/tool-calling) |
| Trace / Span | 追踪记录 / Span | 追踪记录把一次运行记成一棵由 span 组成的树，每次模型调用或工具调用对应一个带计时的 span | [追踪、成本与延迟](/zh/agents/observability) |
| Workflow | 工作流 | 由事先写好的代码安排 LLM 调用的顺序；与之相对的是由模型自己决定流程的 Agent | [工作流与 Agent 的区别](/zh/agents/workflow-vs-agent) |
