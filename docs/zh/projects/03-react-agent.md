# 项目：03-react-agent

> **你将构建**：用纯 Python 从零实现一个 ReAct Agent：带步数、时间、token 预算和循环检测的原生工具调用循环，一个用于规划的 `todo_write` 工具，短期记忆，以及两阶段的上下文压缩。所有功能都用脚本化的假 LLM 离线测试，真实模型是可选的。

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
| `react_text.py` | 文本解析式 ReAct，用来和原生工具调用做对比 |

## 代码讲解

### 1. 统一的一轮模型回复

两种 provider 都返回 `LLMResponse`。它的 `content` 会作为助手回复*原样*追加到历史中，`stop_reason` 决定循环的走向。

<<< @/../projects/03-react-agent/llm.py#response

### 2. 工具把错误变成反馈

`execute` 不会因为工具层面的问题抛异常：未知工具、参数错误和 `ToolError` 都会以 `(message, is_error=True)` 的形式返回，让模型读到错误并自行恢复。

<<< @/../projects/03-react-agent/tools.py#registry

### 3. 待办工具

模型每次都发送完整列表。工具会校验状态，同一时间最多允许一个 `in_progress` 条目，输入非法时列表保持不变。

<<< @/../projects/03-react-agent/tools.py#todo

### 4. 预算与循环检测

预算限制步数、实际耗时和 token 总量。循环检测器统计完全相同的调用：达到 `warn_at` 时跳过这次调用并向模型返回错误；达到 `stop_at` 时结束运行。

<<< @/../projects/03-react-agent/agent.py#budget

<<< @/../projects/03-react-agent/agent.py#loop_detector

### 5. 循环本身

这是整个项目的核心。注意顺序：检查预算 → 按需压缩 → 调用模型 → 追加回复 → 根据 `stop_reason` 分支 → 执行*所有*工具 → 把*所有*结果放进*一条* user 消息发回。

<<< @/../projects/03-react-agent/agent.py#run

### 6. 两阶段压缩

第一阶段清除旧的工具结果；第二阶段把较早的轮次折叠成一段摘要，同时原样保留最近的尾部。尾部总是以 assistant 消息开头，因此工具调用和结果永远不会被拆散，角色也依然交替。原始任务和当前待办列表会被固定写进摘要消息。

<<< @/../projects/03-react-agent/memory.py#compactor

确定性摘要器不调用模型，就能把被折叠的轮次整理成结构化笔记（操作与结果、失败的调用、最后的推理），从而让测试结果完全可预期。使用真实 provider 时，`main.py` 会改用 `LLMSummarizer`。

<<< @/../projects/03-react-agent/memory.py#deterministic_summarizer

### 7. 真实 provider

Anthropic 封装遵循手写工具调用循环的模式：发送 `system`、`tools` 和 `messages`；原样返回 `response.content`，以便作为助手回复追加到历史中。

<<< @/../projects/03-react-agent/llm.py#anthropic

### 8. 对比：文本解析式 ReAct

这是最初 ReAct 提示的解析方式。试着给它一些格式稍有偏差的输出，看看它有多容易出错。

<<< @/../projects/03-react-agent/react_text.py#parse

## 测试覆盖了什么

| 测试文件 | 检查内容 |
|---|---|
| `tests/test_agent.py` | 最终回答会结束循环；并行结果在一条消息中返回且 id 对应；工具错误被反馈给模型；步数、时间（注入时钟）和 token 预算；循环检测先警告后停止；`max_tokens` 和 `refusal` 会停止且不执行工具；demo 能端到端跑通 |
| `tests/test_memory.py` | 低于阈值时不压缩；第一阶段只清除旧结果；第二阶段原样保留尾部、角色交替、固定保留任务和笔记；再次压缩时合并摘要；`LLMSummarizer` 会发送对话记录 |
| `tests/test_tools.py` | 计算器的安全性；注册表的错误处理；文件系统；待办校验；文本 ReAct 解析 |

## 练习

1. **解决抖动问题**。运行 `uv run python main.py --compact-at 700`，观察压缩几乎每一步都会触发。增加一个 `target_tokens` 设置，让压缩把历史缩减到明显低于触发点的水平。
2. **更聪明的循环检测**。检测在两个调用之间来回切换的 Agent（A、B、A、B……）。先写测试。
3. **计划完成才能结束**。如果模型在仍有待办未完成时就给出最终回答，就带着提醒把它打回去一次。这样做可能出什么问题？
4. **加一个检查循环**。添加一个 `validate_summary` 工具，根据笔记检查 `summary.txt`，并要求检查通过后才能结束（见[循环工程](/zh/agents/planning-reflection-loops)）。
5. **真实模型**。用 `--provider anthropic` 和较小的 `--compact-at` 运行，比较 `LLMSummarizer` 和确定性摘要器的输出。
