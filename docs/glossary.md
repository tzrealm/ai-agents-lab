# Glossary

Sorted alphabetically. Please add new terms when you add articles. The Chinese column helps when reading the [中文版](/zh/glossary).

| Term | 中文 | Short definition | Related |
|---|---|---|---|
| A2A (Agent2Agent) | Agent2Agent 协议 | Open protocol for agents built by different teams and frameworks to talk to each other as opaque services (Agent Cards, Tasks, Messages, Artifacts) | [Agent Teams and Protocols](/agents/agent-teams) |
| ACP (Agent Client Protocol) | Agent 客户端协议 | Protocol that lets front ends (IDEs, web UIs) drive different agent harnesses | [Open-Source Harnesses Compared](/agents/open-source-harnesses) |
| Agent | Agent（智能体） | A system where an LLM runs tools in a loop and decides its own next step, until the goal is reached or a stopping condition applies | [What Is an Agent](/agents/what-is-an-agent) |
| Agentic RAG | Agentic RAG（由 Agent 主导的 RAG） | Retrieval exposed as a tool so the agent decides when, what, and how often to search | [Agentic RAG and Memory](/agents/agentic-rag-memory) |
| Agentic System | Agent 类系统 | Umbrella term covering both workflows and agents | [Workflows vs Agents](/agents/workflow-vs-agent) |
| Approval Policy | 审批策略 | Rule for when the harness pauses for a human before acting (e.g. Codex `on-request` / `never`) | [Inside OpenAI Codex CLI](/agents/inside-codex-cli) |
| BM25 | BM25 | Classic keyword ranking function weighting term frequency, rarity (IDF), and document length | [RAG Fundamentals](/agents/rag-fundamentals) |
| Checkpointer | 检查点保存器 | Saves graph state after each step per thread, enabling resume, history, and interrupts | [LangGraph in Depth](/agents/langgraph) |
| Chunking | 分块 | Splitting documents into retrievable, citable pieces, often with overlap | [RAG Fundamentals](/agents/rag-fundamentals) |
| Compounding Errors | 错误累积 | Small per-step error rates multiplying over many steps: success ≈ pⁿ | [Why Demos Break](/agents/why-demos-break) |
| Computer Use | 计算机操作 | An agent operating a GUI through a screenshot → mouse/keyboard action loop | [Multimodal and Real-Time Agents](/agents/multimodal-realtime) |
| Context Compaction | 上下文压缩 | Summarizing or trimming conversation history so long sessions fit in the context window | [Context Compaction](/agents/context-compaction) |
| Context Engineering | 上下文工程 | Systematically designing what goes into the model's input on each turn | [Context Engineering](/agents/context-engineering) |
| Context Rot | 上下文退化 | Degradation of model reliability as the input grows longer and noisier | [Context Engineering](/agents/context-engineering) |
| Context Window | 上下文窗口 | The maximum input the model can see in one call; everything the agent knows this turn | [Core Components](/agents/core-components) |
| Deep Research Agent | 深度研究 Agent | An agent that iteratively plans, searches, reads, and synthesizes a cited report | [Deep Research Agents](/agents/deep-research) |
| Durable Execution | 持久化执行 | Running workflows so progress is recorded and resumed after crashes; side effects run as recorded activities | [Async and Event-Driven Architecture](/agents/async-architecture) |
| Embedding | 嵌入 | A vector representation of text where similar meanings are close together | [RAG Fundamentals](/agents/rag-fundamentals) |
| Eval | 评估 | A repeatable test set and metrics for measuring agent quality | [Evaluating Agents](/agents/evaluating-agents) |
| Evaluator-Optimizer | 评估者-优化者 | A generator and a critic in a loop: draft, critique against criteria, revise, until approved or a round cap | [Orchestrator-Workers & Evaluator-Optimizer](/agents/orchestrator-evaluator) |
| Function Calling / Tool Calling | 函数调用 / 工具调用 | Protocol where the model returns a structured tool request (name, id, JSON input) that your code executes and answers with a matching result | [Tool Calling End to End](/agents/tool-calling) |
| GRPO | 组相对策略优化 | Group Relative Policy Optimization: a PPO variant that drops the value model and uses a group of sampled responses' rewards as the baseline | [Agent Training: SFT and RL](/agents/agent-training) |
| Handoff | 交接 | Transferring control of a conversation from one agent to another, often exposed to the model as a tool | [Agent Teams and Protocols](/agents/agent-teams) |
| Harness | Harness（运行时框架） | The runtime around the model: loop, tools, permissions, sessions, extensions | [What Is a Harness](/agents/what-is-a-harness) |
| Human-in-the-Loop (HITL) | 人工介入 | Pausing an agent at chosen points so a person can approve, edit, reject, or answer before it continues | [Human-in-the-Loop](/agents/human-in-the-loop) |
| Hybrid Search | 混合检索 | Combining keyword (BM25) and vector search results, e.g. with reciprocal rank fusion | [Advanced Retrieval](/agents/advanced-retrieval) |
| Idempotency Key | 幂等键 | A unique key per logical operation so retries return the first result instead of repeating a side effect | [Fault Tolerance](/agents/fault-tolerance) |
| Interrupt | 中断 | Pausing a graph run to wait for external (often human) input, then resuming from the saved state | [LangGraph in Depth](/agents/langgraph) |
| Just-in-time Retrieval | 按需检索 | Giving the agent references and tools to load data when needed, instead of preloading it | [Context Engineering](/agents/context-engineering) |
| Least Privilege | 最小权限 | Give an agent only the tools, paths, and network access the task needs | [Permissions, Approvals, and Sandboxing](/agents/permissions-sandboxing) |
| Lethal Trifecta | 致命三要素 | Private data access + untrusted content + external communication in one agent, which makes data exfiltration possible | [Security: Prompt Injection and Trust Boundaries](/agents/security) |
| LLM | 大语言模型 | Very large language model trained on massive text corpora | [Messages APIs and Structured Output](/agents/messages-api-structured-output) |
| LLM-as-Judge | LLM 评审 | Using a model with a rubric to grade outputs; needs calibration against human labels because of known biases | [Evaluating Agents](/agents/evaluating-agents) |
| Loop Detection | 循环检测 | Harness check that flags an agent repeating the same tool call, then warns or stops it | [The Agent Loop and ReAct](/agents/agent-loop-react) |
| Loop Engineering | 循环工程 | Letting an agent iterate against objective feedback (tests, linters, validators) until checks pass | [Planning, Reflection, and Loop Engineering](/agents/planning-reflection-loops) |
| Loss Masking | 损失掩码 | Computing the training loss only on tokens the model should generate (assistant turns), not on user turns or tool outputs | [Agent Training: SFT and RL](/agents/agent-training) |
| MCP | 模型上下文协议 | Model Context Protocol: an open standard for connecting LLMs to tools and data | [Model Context Protocol (MCP)](/agents/mcp) |
| Orchestrator-Workers | 编排者-执行者 | A central LLM decides subtasks per input, delegates them to workers, and synthesizes the results | [Orchestrator-Workers & Evaluator-Optimizer](/agents/orchestrator-evaluator) |
| Parallel Tool Calls | 并行工具调用 | Several tool requests in one model turn; all results go back together in one message | [Tool Calling End to End](/agents/tool-calling) |
| pass@k / pass^k | pass@k / pass^k | Over k trials: probability at least one succeeds (pass@k) vs all succeed (pass^k, a reliability metric) | [Evaluating Agents](/agents/evaluating-agents) |
| Permission Mode | 权限模式 | A harness-wide default for which tool calls run, ask, or are denied (e.g. Manual, acceptEdits, plan, bypass) | [Permissions, Approvals, and Sandboxing](/agents/permissions-sandboxing) |
| Progressive Disclosure | 渐进式加载 | Loading context in stages (metadata first, full instructions on match, files only when needed) | [Skills: Loading Knowledge on Demand](/agents/skills) |
| Prompt Chaining | 提示词链 | A fixed sequence of LLM calls, each using the previous output, with programmatic gates between steps | [Workflow Patterns](/agents/workflow-patterns) |
| Prompt Injection | 提示词注入 | Malicious instructions hidden in inputs (web pages, files, tool results) that try to hijack the agent | [Security: Prompt Injection and Trust Boundaries](/agents/security) |
| RAG | 检索增强生成 | Retrieval-augmented generation: retrieve relevant documents and add them to the prompt | [RAG Fundamentals](/agents/rag-fundamentals) |
| ReAct | ReAct | An agent loop that interleaves reasoning and actions (tool calls) | [The Agent Loop and ReAct](/agents/agent-loop-react) |
| Reciprocal Rank Fusion (RRF) | 倒数排名融合 | Merging ranked lists by summing 1/(k + rank); needs no score normalization | [Advanced Retrieval](/agents/advanced-retrieval) |
| Reducer | 合并函数 | A function that merges a node's update into a state key (e.g. append messages); required when parallel nodes write the same key | [LangGraph in Depth](/agents/langgraph) |
| Reflection | 反思 | An agent critiquing its own attempt and carrying the lesson into the next one (e.g. Reflexion) | [Planning, Reflection, and Loop Engineering](/agents/planning-reflection-loops) |
| Reflexion | Reflexion | Improving an agent across attempts by storing verbal reflections on failures in memory, without weight updates | [Agent Self-Evolution](/agents/self-evolution) |
| Reward Hacking | 奖励作弊 | A policy exploiting flaws in the reward (e.g. editing tests) instead of solving the intended task | [Agent Training: SFT and RL](/agents/agent-training) |
| Sandbox | 沙箱 | OS-enforced limits on what an agent's processes can reach (files, network), independent of the model's decisions | [Permissions, Approvals, and Sandboxing](/agents/permissions-sandboxing) |
| Scratchpad | 草稿区 | Working notes or a plan the agent maintains during a task, in or outside the context | [Context, State, and Memory](/agents/context-state-memory) |
| Session Log | 会话日志 | Append-only record of every message, tool call, and decision; the source of truth for resume, fork, and replay | [Session Logs, Resume, and Interrupts](/agents/sessions-interrupts) |
| Skill | 技能 | Packaged instructions and resources an agent loads on demand | [Skills: Loading Knowledge on Demand](/agents/skills) |
| StateGraph | 状态图 | LangGraph's builder: shared typed state, nodes that return partial updates, and edges that pick the next node | [LangGraph in Depth](/agents/langgraph) |
| Stop Reason | 停止原因 | Field telling why the model stopped (end_turn, tool_use, max_tokens, refusal, ...); the loop branches on it | [Messages APIs and Structured Output](/agents/messages-api-structured-output) |
| Streamable HTTP | Streamable HTTP | MCP's remote transport: each message is an HTTP POST to one endpoint; replies are JSON or a request-scoped SSE stream | [Model Context Protocol (MCP)](/agents/mcp) |
| Structured Output | 结构化输出 | Constraining a response to valid JSON matching a given schema | [Messages APIs and Structured Output](/agents/messages-api-structured-output) |
| Subagent | 子 Agent | An agent delegated a subtask with its own isolated context | [Subagents and Context Isolation](/agents/subagents) |
| TF-IDF | 词频-逆文档频率 | Term weight that is high when a term is frequent in a document but rare across the corpus | [Project: 04-rag-pipeline](/projects/04-rag-pipeline) |
| Tool Runner | 工具运行器 | SDK helper that runs the tool-call loop for you (e.g. Anthropic's `tool_runner`) | [SDKs Compared](/agents/sdk-comparison) |
| Tool Use | 工具调用 | Letting an LLM call external functions or APIs (a.k.a. function calling) | [Tool Calling End to End](/agents/tool-calling) |
| Trace / Span | 追踪记录 / Span | A trace records one run as a tree of timed spans, one per model call or tool call | [Tracing, Cost, and Latency](/agents/observability) |
| Workflow | 工作流 | LLM calls orchestrated through predefined code paths, as opposed to model-directed control flow | [Workflows vs Agents](/agents/workflow-vs-agent) |
