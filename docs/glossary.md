# Glossary

Sorted alphabetically. Please add new terms when you add articles. The Chinese column helps when reading the [中文版](/zh/glossary).

| Term | 中文 | Short definition | Related |
|---|---|---|---|
| Agent | 智能体 | An LLM running in a loop that decides its own next action until the goal is reached | [What Is an Agent](/agents/what-is-an-agent) |
| Agentic System | 智能体系统 | Umbrella term covering both workflows and agents | [Workflows vs Agents](/agents/workflow-vs-agent) |
| Compounding Errors | 错误累积 | Small per-step error rates multiplying over many steps: success ≈ pⁿ | [Why Demos Break](/agents/why-demos-break) |
| Context Compaction | 上下文压缩 | Summarizing or trimming conversation history so long sessions fit in the context window | [Roadmap](/roadmap) |
| Context Engineering | 上下文工程 | Systematically designing what goes into the model's input on each turn | [Roadmap](/roadmap) |
| Context Window | 上下文窗口 | The maximum input the model can see in one call; everything the agent knows this turn | [Core Components](/agents/core-components) |
| Eval | 评估 | A repeatable test set and metrics for measuring agent quality | [Roadmap](/roadmap) |
| Harness | Harness（运行时框架） | The runtime around the model: loop, tools, permissions, sessions, extensions | [Core Components](/agents/core-components) |
| LLM | 大语言模型 | Very large language model trained on massive text corpora | [Roadmap](/roadmap) |
| MCP | 模型上下文协议 | Model Context Protocol: an open standard for connecting LLMs to tools and data | [Roadmap](/roadmap) |
| Prompt Injection | 提示词注入 | Malicious instructions hidden in inputs (web pages, files, tool results) that try to hijack the agent | [Why Demos Break](/agents/why-demos-break) |
| RAG | 检索增强生成 | Retrieval-augmented generation: retrieve relevant documents and add them to the prompt | [Roadmap](/roadmap) |
| ReAct | ReAct | An agent loop that interleaves reasoning and actions (tool calls) | [What Is an Agent](/agents/what-is-an-agent) |
| Skill | 技能 | Packaged instructions and resources an agent loads on demand | [Roadmap](/roadmap) |
| Subagent | 子 Agent | An agent delegated a subtask with its own isolated context | [Roadmap](/roadmap) |
| Tool Use | 工具调用 | Letting an LLM call external functions or APIs (a.k.a. function calling) | [Roadmap](/roadmap) |
| Workflow | 工作流 | LLM calls orchestrated through predefined code paths, as opposed to model-directed control flow | [Workflows vs Agents](/agents/workflow-vs-agent) |
