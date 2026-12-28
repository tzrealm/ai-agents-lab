# 实践项目

学习路线的实践项目都放在仓库的 [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) 目录下，目录名开头的数字就是阶段编号。

| 项目 | 阶段 | 要做什么 |
|---|---|---|
| [`02-tool-calling-loop`](./02-tool-calling-loop) | 2 | 完整的工具调用循环：计算器/天气/单位换算工具、并行调用、is_error 结果、步数上限；默认用输出固定的假 LLM，也可以换成 Anthropic 的真实模型 |
| [`03-react-agent`](./03-react-agent) | 3 | 从零实现的 ReAct Agent：预算、循环检测、待办清单规划、短期记忆和两阶段上下文压缩 |
| [`04-rag-pipeline`](./04-rag-pipeline) | 4 | 从零实现可离线运行的 RAG：分块、BM25、TF-IDF 向量、RRF 混合检索、带引用的回答，再升级为 Agentic RAG，让 Agent 用 search 工具自己检索 |
| [`05-mcp-server`](./05-mcp-server) | 5 | 一个安全的 MCP 服务器（Python SDK 2.x `MCPServer`）：限定在沙箱内的笔记工具、文本统计、单位换算、资源、提示词，以及进程内客户端测试 |
| [`05-langgraph-basics`](./05-langgraph-basics) | 5 | 用 LangGraph `StateGraph` 重写阶段 3 的 ReAct Agent：agent/工具节点、条件边、步数上限、审批中断、检查点、并行分发与汇总 |
| [`06-research-assistant`](./06-research-assistant) | 6 | 编排者规划子任务，同时派出多个上下文相互隔离的研究子 Agent 检索离线文档库，草稿交给评估者反复把关修改，最后由人工审批 |
| [`07-mini-coding-agent`](./07-mini-coding-agent) | 7 | 最小的编程 Agent：只能在工作区内使用的文件与 shell 工具、allow/ask/deny 权限检查、可恢复的只追加 JSONL 会话日志、上下文压缩和预算控制 |
| [`08-agent-evals`](./08-agent-evals) | 8 | 评估框架：YAML 评估集、按结果、执行轨迹和 LLM 评审打分的评分器，多次试验的 pass@k 与 pass^k、JSONL 追踪记录，以及 CI 回归检查 |

## 如何运行

所有 Python 项目都用 [uv](https://docs.astral.sh/uv/) 管理，每个项目的依赖互相独立：

```bash
cd projects/<项目目录>
uv sync          # 安装依赖
uv run pytest    # 运行测试
```

测试用的是输出固定的假模型，没有 API key 也能跑。

想用真实模型但没有 API key，可以[用本地模型运行项目（Ollama）](./local-models)。

::: tip 国内加速
可以设置 `UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` 使用清华镜像。
:::
