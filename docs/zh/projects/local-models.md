# 用本地模型运行项目（Ollama）

> **一句话总结**：没有 API key 也能用真实模型练习。[Ollama](https://ollama.com/) 提供[兼容 Anthropic 的接口](https://docs.ollama.com/api/anthropic-compatibility)，凡是会调用模型的项目，设置几个环境变量就能连上本地模型，不用改代码。不过本地小模型更慢，也更容易出错，结果要自己核对。

## 准备

先安装并启动 Ollama，然后运行：

```bash
ollama pull qwen3.5:9b                # about 7.6 GB; any model with tool support should work

export ANTHROPIC_BASE_URL=http://localhost:11434
export ANTHROPIC_API_KEY=ollama       # any non-empty value
export AGENT_MODEL=qwen3.5:9b
export WORKER_MODEL=qwen3.5:9b        # only used by project 06
export JUDGE_MODEL=qwen3.5:9b         # only used by project 08
```

这样做能行，是因为 Anthropic SDK 会从 `ANTHROPIC_BASE_URL` 读取服务地址，LangGraph 项目用的 `langchain-anthropic` 也一样。这些变量只在当前终端有效。

## 运行项目

进入 `projects/<项目目录>`，先运行 `uv sync`，再运行下表中的命令。表里的结果是在一台 32 GB 内存的 Mac 上，用 Ollama 0.40.11 和 `qwen3.5:9b` 各跑一次得到的，你的结果可能不同。

| 项目 | 命令 | 实测结果 |
|---|---|---|
| [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) | `uv run --extra anthropic python main.py --provider anthropic` | 调用模型 3 次，答案正确 |
| [`03-react-agent`](/zh/projects/03-react-agent) | `uv run python main.py --provider anthropic` | 文件写对了，但随后超出 120 秒的时间预算，状态为 `timeout` |
| [`04-rag-pipeline`](/zh/projects/04-rag-pipeline) | `uv run python main.py --provider anthropic --mode agentic "What is episodic memory?"` | 17 秒，答案正确，带引用 |
| [`05-langgraph-basics`](/zh/projects/05-langgraph-basics) | `uv run --extra anthropic python main.py --provider anthropic` | 20 秒，顺利完成 |
| [`06-research-assistant`](/zh/projects/06-research-assistant) | `uv run python main.py --provider anthropic "How do evaluator loops decide when to stop?"` | **15 分钟没跑完**；两个模型都换成 `llama3.1` 后，90 秒跑完 |
| [`07-mini-coding-agent`](/zh/projects/07-mini-coding-agent) | `AGENT_PROVIDER=anthropic uv run python main.py` | 33 秒找到并修好 bug，测试通过 |
| [`08-agent-evals`](/zh/projects/08-agent-evals) | `uv run --extra anthropic python main.py --provider anthropic --trials 1 --k 1` | 16 个用例 280 秒没跑完；只跑 3 个用例约 3 分钟，通过 1 个 |

[`05-mcp-server`](/zh/projects/05-mcp-server) 不在表里，因为这个服务器本身不调用模型。

## 需要注意的地方

- **跑完不等于答对。** 在 03 项目里，`llama3.1` 只用 15 秒就跑完了，状态也是 `done`，但它根本没读到笔记，数字是自己编的。
- **速度慢。** 第一次调用还要先把模型加载进内存。`qwen3.5:9b` 会先思考再回答，遇到开放式的问题（比如 06 项目的规划步骤），可能要想一分钟以上。如果看起来卡住了，可以换个小一点的任务，或换个更快的模型。
- **并行调用可能要排队。** 06 项目会同时运行多个子 Agent，但它们共用一块 GPU。
- **`strict: true` 不起作用。** 我们实测，Ollama 会接受工具定义里的这个字段，但不会真的按 Schema 限制参数，所以自己的代码里还是要检查工具参数。
- **只支持 Anthropic API 的一部分功能。** 例如不支持 `tool_choice` 和 token 计数。
- **08 项目显示的成本不适用。** 它是按示例价格算的，本地运行没有 API 费用。

## 换回 Claude

```bash
unset ANTHROPIC_BASE_URL AGENT_MODEL WORKER_MODEL JUDGE_MODEL
export ANTHROPIC_API_KEY=...          # your real key; never commit it
```
