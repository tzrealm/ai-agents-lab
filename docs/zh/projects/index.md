# 实践项目

学习路线的每个阶段都在仓库的 [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) 目录下配有实践项目，目录名以阶段编号开头。

| 项目 | 阶段 | 要做什么 | 状态 |
|---|---|---|---|
| [`02-tool-calling-loop`](./02-tool-calling-loop) | 2 | 完整的工具调用循环：计算器/天气/单位换算工具、并行调用、is_error 结果、步数上限；确定性假 LLM + 可选 Anthropic 真实模型 | 已完成 |
| [`03-react-agent`](./03-react-agent) | 3 | 从零实现的 ReAct Agent：预算、循环检测、待办规划、短期记忆与两阶段上下文压缩 | 已完成 |
| [`04-rag-pipeline`](./04-rag-pipeline) | 4 | 从零实现离线 RAG：分块、BM25、TF-IDF 向量、RRF 混合检索、带引用的回答，再升级为通过 search 工具的智能体式检索 | 已完成 |
| [`05-mcp-server`](./05-mcp-server) | 5 | 一个安全的 MCP 服务器（Python SDK 2.x `MCPServer`）：沙箱化笔记工具、文本统计、单位换算、资源、提示词，以及进程内客户端测试 | 已完成 |
| [`05-langgraph-basics`](./05-langgraph-basics) | 5 | 用 LangGraph `StateGraph` 重写阶段 3 的 ReAct Agent：agent/工具节点、条件边、步数上限、审批中断、检查点、扇出/扇入 | 已完成 |
| [`06-research-assistant`](./06-research-assistant) | 6 | 编排者规划子任务，并行派发上下文隔离的研究子 Agent 检索离线语料，经评估者循环修订草稿，最后由人工审批 | 已完成 |
| [`07-mini-coding-agent`](./07-mini-coding-agent) | 7 | 最小的 Coding Agent：限定在工作区内的文件与 shell 工具、allow/ask/deny 权限闸门、可恢复的追加式 JSONL 会话日志、上下文压缩和预算控制 | 已完成 |
| [`08-agent-evals`](./08-agent-evals) | 8 | 评估框架：YAML 评估集、结果/轨迹/LLM 评审评分器、多次试验的 pass@k 与 pass^k、JSONL 追踪，以及 CI 回归门禁 | 已完成 |

## 如何运行

所有 Python 项目都用 [uv](https://docs.astral.sh/uv/) 管理，每个项目有自己独立的依赖：

```bash
cd projects/<项目目录>
uv sync          # 安装依赖
uv run pytest    # 运行测试
```

测试使用确定性的假模型，不需要 API key 也能运行。

::: tip 国内加速
可以设置 `UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 使用清华镜像。
:::
