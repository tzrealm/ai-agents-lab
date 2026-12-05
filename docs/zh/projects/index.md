# 实践项目

学习路线的每个阶段都在仓库的 [`projects/`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects) 目录下配有实践项目，目录名以阶段编号开头。

| 项目 | 阶段 | 要做什么 | 状态 |
|---|---|---|---|
| `02-tool-calling-loop` | 2 | 完整的工具调用循环，使用假模型 | 计划中 |
| `03-react-agent` | 3 | 从零实现 ReAct Agent，含规划、记忆和上下文压缩 | 计划中 |
| `04-rag-pipeline` | 4 | 对本站文档做检索问答，再升级为 Agentic RAG | 计划中 |
| `05-mcp-server` | 5 | 暴露几个实用工具的 MCP server | 计划中 |
| `05-langgraph-basics` | 5 | 用 LangGraph 重写阶段 3 的 Agent | 计划中 |
| `06-research-assistant` | 6 | 编排者 + 并行研究子 Agent + 评估者 | 计划中 |
| `07-mini-coding-agent` | 7 | 带权限闸门和会话日志的最小 Coding Agent | 计划中 |
| `08-agent-evals` | 8 | 为阶段 6 的项目加上评估和链路追踪 | 计划中 |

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
