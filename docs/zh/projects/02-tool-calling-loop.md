# 02 · 工具调用循环

> **你将构建**：一个用纯 Python 写成的完整工具调用循环——工具定义、分发、并行执行、`is_error` 结果、停止原因处理和步数上限——用确定性的假 LLM 做测试，并可选接入基于 Anthropic API 的真实模型。

- **先读**：[工具调用全流程](/zh/agents/tool-calling)、[Messages API 与结构化输出](/zh/agents/messages-api-structured-output)、[写出模型好用的工具](/zh/agents/tool-design)
- **源码**：仓库中的 `projects/02-tool-calling-loop/`
- **所属阶段**：[阶段 2 · LLM API 与工具调用](/zh/roadmap)

## 运行

```bash
cd projects/02-tool-calling-loop
uv sync
uv run python main.py     # scripted demo, no API key
uv run pytest             # no network, no key

# optional: real model
export ANTHROPIC_API_KEY=...          # never commit keys
uv run --extra anthropic python main.py --provider anthropic "What's 2 ** 16 km in miles?"
```

默认 Demo 的输出：

```text
  step 1 | get_weather({"city": "Paris"}) -> [ok] Paris: 18.5 °C, light rain
  step 1 | get_weather({"city": "Tokyo"}) -> [ok] Tokyo: 24.0 °C, sunny
  step 2 | convert_units({"value": 18.5, "from_unit": "c", "to_unit": "f"}) -> [ok] 18.5 c = 65.3 f
  step 2 | calculator({"expression": "avg(18.5, 24)"}) -> [ERROR] Unsupported syntax (function calls). ...
  step 3 | calculator({"expression": "(18.5 + 24) / 2"}) -> [ok] 21.25

status: completed after 4 model call(s)
```

第 1 步是两个并行调用，第 2 步出现一个错误结果，第 3 步修正后重试，第 4 步给出最终答案。

## 架构

```mermaid
flowchart LR
    M["main.py"] --> A["agent.py<br/>run_agent"]
    A --> L["llm.py<br/>LLMProvider"]
    A --> R["tools.py<br/>ToolRegistry"]
    L --> F["ScriptedLLM"]
    L --> N["AnthropicLLM"]
    R --> T["计算器<br/>天气、单位"]
```

| 文件 | 职责 |
|---|---|
| `llm.py` | Provider 协议；脚本化的假 LLM；可选的 Anthropic 适配器 |
| `tools.py` | 工具定义与实现；永不抛异常的注册表 |
| `agent.py` | 循环：调用模型 → 执行工具 → 一条结果消息 → 重复 |
| `main.py` | 命令行入口和脚本化的 Demo 对话 |

## 代码导读

### 1. 一个小到可以伪造的 Provider 接口

循环只需要 `complete(system, messages, tools) -> LLMResponse`。`LLMResponse` 保存 assistant 轮次的两种视图：解析后的 `content`（文本和 `tool_use` 块）供循环逻辑使用；`raw_content` 原样追加进历史——这样循环不解析的块（比如思考块）也能完整往返。

<<< @/../projects/02-tool-calling-loop/llm.py#types

假 LLM 按脚本回放。每一步可以是固定响应，也可以是一个以当前对话为输入的函数，这样最终答案就能依赖真实的工具结果。每次请求都会被记录下来，方便断言。

<<< @/../projects/02-tool-calling-loop/llm.py#fake

### 2. 工具：给模型读的定义，给你跑的函数

每个 `Tool` 把发给模型的三个字段和背后的 Python 函数绑在一起。描述写明了返回什么、做不到什么；Schema 使用了 `enum` 和 `additionalProperties: false`。

<<< @/../projects/02-tool-calling-loop/tools.py#definitions

注册表是安全网：未知工具、缺失或多余的参数、带有面向模型提示的 `ToolError`，甚至意料之外的异常，都会变成 `ToolResult(..., is_error=True)`，而不会让循环崩溃。

<<< @/../projects/02-tool-calling-loop/tools.py#registry

### 3. 执行一轮：并行、有序、一条消息

`pool.map` 并发执行调用，但按调用顺序返回结果；`zip(..., strict=True)` 把每个结果和对应的 `tool_use` id 配对，所有结果放进**一条** user 消息。

<<< @/../projects/02-tool-calling-loop/agent.py#execute

### 4. 循环与出口

循环根据 `stop_reason` 分支：`tool_use` 继续；`end_turn` 返回答案；`max_tokens` 和 `refusal` 作为状态上报而不是抛异常；其他原因带着该原因停止；`max_steps` 给整个过程设上限。

<<< @/../projects/02-tool-calling-loop/agent.py#loop

### 5. 真实 Provider

`AnthropicLLM` 用 `client.messages.create(...)` 发起同样的调用，转换 `text` 和 `tool_use` 块，并把 `response.content` 作为 `raw_content` 原样传递。它不传采样参数、不传思考配置、也不强制 `tool_choice`——较新的 Claude 模型会拒绝第一项和最后一项，而自适应思考本身就是默认行为。SDK 采用延迟导入，所以测试永远不需要它。

<<< @/../projects/02-tool-calling-loop/llm.py#anthropic

### 6. 脚本化 Demo

<<< @/../projects/02-tool-calling-loop/main.py#demo-script

## 测试覆盖了什么

| 测试 | 验证的性质 |
|---|---|
| `test_parallel_tool_calls_return_all_results_in_one_user_message_in_order` | 一条 user 消息，id `a, b, c` 按调用顺序排列 |
| `test_parallel_execution_preserves_order_even_when_calls_finish_out_of_order` | 第一个调用即使更慢，也排在第一位 |
| `test_tool_error_is_sent_back_with_is_error_and_loop_continues` | 错误结果送达模型，循环得以恢复 |
| `test_unknown_tool_does_not_crash_the_loop` | 模型臆造的工具名会变成错误结果 |
| `test_step_limit_stops_a_model_that_never_finishes` | `max_steps` 限制模型调用次数 |
| `test_max_tokens_and_refusal_are_reported_not_raised` | 非正常的停止原因会被上报 |
| `test_assistant_turn_is_appended_unchanged` | 原始内容（如思考块）被保留 |
| `test_anthropic_provider_parses_blocks_and_keeps_raw_content` | 用替身客户端测试适配器解析，无需网络 |

## 练习

1. 给每个工具定义加上 `strict: true`，想一想注册表里哪些检查因此变得多余。
2. 增加按工具计的重试预算：同一工具连续出错两次后，停止并上报。
3. 增加一个可能返回大量文本的 `search_notes` 工具，再加上截断和"请缩小查询范围"的提示。
4. 为同一个 `LLMProvider` 协议写一个 `GeminiLLM` 或 `OpenAILLM` 适配器（见 [SDK 对比](/zh/agents/sdk-comparison)）。
5. 把 Anthropic 适配器改成流式，边收到文本增量边打印。

下一步：[Agent 循环与 ReAct](/zh/agents/agent-loop-react) 以及项目 [`03-react-agent`](/zh/projects/03-react-agent)。
