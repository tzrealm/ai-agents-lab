# 项目：03-react-agent

> **你将构建**：用纯 Python 从零实现一个 ReAct Agent。它使用模型原生的工具调用，循环有步数、时间、token 预算，还能检测重复调用；另外还有用于规划的 `todo_write` 工具、短期记忆，以及分两个阶段的上下文压缩。所有功能都用按脚本回答的假 LLM 离线测试，真实模型可选。

- **代码**：[`projects/03-react-agent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/03-react-agent)
- **先读**：[Agent 循环与 ReAct](/zh/agents/agent-loop-react)、[上下文、状态与记忆](/zh/agents/context-state-memory)、[上下文工程](/zh/agents/context-engineering)、[上下文压缩](/zh/agents/context-compaction)、[规划、反思与循环工程](/zh/agents/planning-reflection-loops)

## 如何运行

```bash
cd projects/03-react-agent
uv sync
uv run python main.py                  # scripted fake LLM: offline and deterministic
uv run python main.py --compact-at 500 # compact more aggressively
uv run pytest
```

想试试真实模型（可选，默认使用假模型）：

```bash
export ANTHROPIC_API_KEY=...                 # never commit keys
export AGENT_MODEL=claude-opus-5-5           # optional; this is the default
uv run python main.py --provider anthropic   # or AGENT_PROVIDER=anthropic
```

没有 API key？可以[用本地模型运行（Ollama）](/zh/projects/local-models)。

## 架构

```mermaid
flowchart LR
    M[main.py] --> A[Agent.run]
    A --> B{"预算够吗?"}
    B -->|否| X[停止并返回状态]
    B -->|是| C[Compactor]
    C --> L[LLM.complete]
    L --> D{"有工具调用?"}
    D -->|否| F[最终回答]
    D -->|是| G[LoopDetector]
    G --> T[ToolRegistry]
    T --> H[ShortTermMemory]
    H --> B
```

| 模块 | 职责 |
|---|---|
| `llm.py` | `LLMResponse`；假模型 `ScriptedLLM` 和 `RepeatLLM`；可选的 `AnthropicLLM` |
| `tools.py` | `ToolRegistry`、安全计算器、内存文件系统、`TodoList` |
| `memory.py` | `ShortTermMemory`、`Compactor`、`DeterministicSummarizer`、`LLMSummarizer` |
| `agent.py` | `Budget`、`LoopDetector`，以及 `Agent.run` 中的循环 |
| `react_text.py` | 靠解析文本实现的 ReAct，用来和原生工具调用做对比 |

## 代码讲解

### 1. 统一的模型回复格式

两种 provider 都返回 `LLMResponse`。它的 `content` 会作为助手回复*原样*追加到历史中，`stop_reason` 决定循环下一步做什么。

<<< @/../projects/03-react-agent/llm.py#response

### 2. 工具把错误变成反馈

工具出问题时，`execute` 不会抛异常：未知工具、参数错误和 `ToolError` 都会以 `(message, is_error=True)` 的形式返回，让模型看到错误并自己改正。

<<< @/../projects/03-react-agent/tools.py#registry

### 3. 待办工具

模型每次都发送完整列表。工具会检查每项的状态，最多允许一个条目是 `in_progress`；输入不合法时，列表保持不变。

<<< @/../projects/03-react-agent/tools.py#todo

### 4. 预算与循环检测

预算限制步数、实际耗时和 token 总量。循环检测器统计完全相同的调用出现了几次：达到 `warn_at` 时跳过这次调用并向模型返回错误；达到 `stop_at` 时结束运行。

<<< @/../projects/03-react-agent/agent.py#budget

<<< @/../projects/03-react-agent/agent.py#loop_detector

### 5. 循环本身

这是整个项目的核心。注意顺序：检查预算 → 按需压缩 → 调用模型 → 追加回复 → 根据 `stop_reason` 决定下一步 → 执行*所有*工具 → 把*所有*结果放进*一条* user 消息发回。

<<< @/../projects/03-react-agent/agent.py#run

### 6. 两阶段压缩

第一阶段清除旧的工具结果；第二阶段把较早的对话合并成一段摘要，最近的几条消息则原样保留。保留的部分总是以 assistant 消息开头，这样工具调用和对应的结果不会被拆开，user 和 assistant 也仍然交替出现。原始任务和当前待办列表总会写进摘要消息。

<<< @/../projects/03-react-agent/memory.py#compactor

确定性摘要器不调用模型，直接把较早的对话整理成结构化笔记（操作与结果、失败的调用、最后的推理），所以测试结果每次都一样。使用真实 provider 时，`main.py` 会改用 `LLMSummarizer`。

<<< @/../projects/03-react-agent/memory.py#deterministic_summarizer

### 7. 真实 provider

Anthropic 的封装采用手写工具调用循环的方式：发送 `system`、`tools` 和 `messages`，再原样返回 `response.content`，好把它作为助手回复追加到历史中。

<<< @/../projects/03-react-agent/llm.py#anthropic

### 8. 对比：靠解析文本实现的 ReAct

最初的 ReAct 就是这样解析模型输出的。试着给它一些格式稍有问题的输出，看看它有多容易出错。

<<< @/../projects/03-react-agent/react_text.py#parse

## 测试覆盖了什么

| 测试文件 | 检查内容 |
|---|---|
| `tests/test_agent.py` | 给出最终回答后循环结束；并行结果放在一条消息里返回，id 能对上；工具错误会反馈给模型；步数、时间（用传入的假时钟）和 token 预算；循环检测先警告后停止；遇到 `max_tokens` 和 `refusal` 会停止，不执行工具；demo 能完整跑通 |
| `tests/test_memory.py` | 低于阈值时不压缩；第一阶段只清除旧结果；第二阶段原样保留最近的消息，角色交替，任务和笔记始终保留；再次压缩时合并摘要；`LLMSummarizer` 会把对话记录发给模型 |
| `tests/test_tools.py` | 计算器的安全性；注册表的错误处理；文件系统；待办列表的校验；文本 ReAct 的解析 |

## 练习

1. **解决反复压缩的问题**。运行 `uv run python main.py --compact-at 700`，你会看到几乎每一步都触发压缩。增加一个 `target_tokens` 设置，让历史压缩后明显小于触发阈值。
2. **更聪明的循环检测**。检测 Agent 在两个调用之间来回切换的情况（A、B、A、B……）。先写测试。
3. **计划完成才能结束**。如果还有待办没完成，模型就给出了最终回答，就提醒它一次，让它继续。这样做可能出什么问题？
4. **加一个检查循环**。添加一个 `validate_summary` 工具，根据笔记检查 `summary.txt`，并要求检查通过后才能结束（见[循环工程](/zh/agents/planning-reflection-loops)）。
5. **真实模型**。用 `--provider anthropic` 和较小的 `--compact-at` 运行，比较 `LLMSummarizer` 和确定性摘要器的输出。
