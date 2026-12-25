# 02 · 工具调用循环

> **你将构建**：用纯 Python 写一个完整的工具调用循环，包括工具定义、分发、并行执行、`is_error` 结果、停止原因处理和步数上限。测试使用输出固定的假 LLM，也可以选择通过 Anthropic API 接入真实模型。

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

第 1 步并行调用两个工具，第 2 步出现一个错误结果，第 3 步改正后重试，第 4 步给出最终答案。

### 用本地模型运行（Ollama）

没有 API key 也能用真实模型练习。[Ollama](https://ollama.com/) 提供[兼容 Anthropic 的接口](https://docs.ollama.com/api/anthropic-compatibility)，而 Anthropic SDK 会从 `ANTHROPIC_BASE_URL` 读取服务地址，所以代码一行不用改，就能连上本地模型。先启动 Ollama，然后运行：

```bash
ollama pull qwen3.5:9b                # about 7.6 GB; any model with tool support works

export ANTHROPIC_BASE_URL=http://localhost:11434
export ANTHROPIC_API_KEY=ollama       # any non-empty value
export AGENT_MODEL=qwen3.5:9b
uv run --extra anthropic python main.py --provider anthropic
```

下面是用 Ollama 0.40.11 和 `qwen3.5:9b` 跑 Demo 问题的一次结果，共调用模型 3 次（每次运行的输出可能不同）：

```text
  step 1 | get_weather({"city": "Paris"}) -> [ok] Paris: 18.5 °C, light rain
  step 1 | get_weather({"city": "Tokyo"}) -> [ok] Tokyo: 24.0 °C, sunny
  step 2 | convert_units({"value": 18.5, "from_unit": "c", "to_unit": "f"}) -> [ok] 18.5 c = 65.3 f
  step 2 | calculator({"expression": "(18.5 + 24.0) / 2"}) -> [ok] 21.25

status: completed after 3 model call(s)
```

- 第一次调用比较慢，因为要先把模型加载进内存。
- Ollama 只支持 Anthropic API 的一部分功能，例如不支持 `tool_choice` 和 token 计数。
- 想换回 Claude，运行 `unset ANTHROPIC_BASE_URL AGENT_MODEL`，再设置真实的 API key。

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
| `llm.py` | Provider 协议；按脚本回答的假 LLM；可选的 Anthropic 适配器 |
| `tools.py` | 工具定义与实现；不会抛异常的注册表 |
| `agent.py` | 循环：调用模型 → 执行工具 → 把结果放进一条消息 → 重复 |
| `main.py` | 命令行入口和预设好的 Demo 对话 |

## 代码导读

### 1. 接口足够小，很容易写一个假 Provider

循环只需要 `complete(system, messages, tools) -> LLMResponse`。`LLMResponse` 用两种形式保存 assistant 的回复：解析后的 `content`（文本和 `tool_use` 块）给循环逻辑用；`raw_content` 则原样追加进历史。这样，循环不解析的块（比如思考块）也能完整地传回给模型。

<<< @/../projects/02-tool-calling-loop/llm.py#types

假 LLM 按脚本回放。每一步可以是固定响应，也可以是一个函数，根据当前对话生成响应，这样最终答案就能用上真实的工具结果。每次请求都会记录下来，方便在测试中检查。

<<< @/../projects/02-tool-calling-loop/llm.py#fake

### 2. 工具：定义给模型看，函数由你执行

每个 `Tool` 把发给模型的三个字段和背后的 Python 函数绑在一起。描述里写清楚工具返回什么、做不到什么；Schema 使用了 `enum` 和 `additionalProperties: false`。

<<< @/../projects/02-tool-calling-loop/tools.py#definitions

注册表负责拦住各种错误：未知工具、缺少或多余的参数、带有给模型看的提示的 `ToolError`，甚至意料之外的异常，都会变成 `ToolResult(..., is_error=True)`，不会让循环崩溃。

<<< @/../projects/02-tool-calling-loop/tools.py#registry

### 3. 执行一轮：并行执行，按顺序放进一条消息

`pool.map` 并发执行调用，但按调用顺序返回结果；`zip(..., strict=True)` 把每个结果和对应的 `tool_use` id 配对，所有结果放进**一条** user 消息。

<<< @/../projects/02-tool-calling-loop/agent.py#execute

### 4. 循环，以及什么时候停

每一轮循环做这几件事：

1. **调用模型**：发送系统提示词、完整的 `messages` 和工具定义。
2. **保存回复**：把模型的回复原样加入 `messages`。
3. **判断停止原因**：不是 `tool_use` 就结束，并返回对应状态。
4. **执行工具**：把所有结果放进一条 user 消息，加入 `messages`，进入下一轮。

模型自己不记事，全靠 `messages` 知道之前发生了什么，所以第 2 步和第 4 步都不能少。

循环根据 `stop_reason` 决定下一步：`tool_use` 就继续；`end_turn` 就返回答案；`max_tokens` 和 `refusal` 会作为状态返回，不抛异常；遇到其他原因就停止，并返回这个原因；`max_steps` 限制总步数。

<<< @/../projects/02-tool-calling-loop/agent.py#loop

### 5. 真实 Provider

`AnthropicLLM` 用 `client.messages.create(...)` 发起同样的调用，转换 `text` 和 `tool_use` 块，并把 `response.content` 作为 `raw_content` 原样传递。它不传采样参数和思考配置，也不强制指定 `tool_choice`：较新的 Claude 模型不接受采样参数，也不接受强制指定工具，而自适应思考（由模型决定想多久）本来就是默认行为。SDK 只在用到时才导入，所以跑测试不需要安装它。

<<< @/../projects/02-tool-calling-loop/llm.py#anthropic

### 6. Demo 脚本

<<< @/../projects/02-tool-calling-loop/main.py#demo-script

## 测试覆盖了什么

| 测试 | 验证什么 |
|---|---|
| `test_parallel_tool_calls_return_all_results_in_one_user_message_in_order` | 一条 user 消息，id `a, b, c` 按调用顺序排列 |
| `test_parallel_execution_preserves_order_even_when_calls_finish_out_of_order` | 第一个调用即使更慢，结果也排在第一位 |
| `test_tool_error_is_sent_back_with_is_error_and_loop_continues` | 错误结果会传给模型，循环能继续 |
| `test_unknown_tool_does_not_crash_the_loop` | 模型编造的工具名会变成错误结果 |
| `test_step_limit_stops_a_model_that_never_finishes` | `max_steps` 限制模型调用次数 |
| `test_max_tokens_and_refusal_are_reported_not_raised` | 非正常的停止原因会作为状态返回 |
| `test_assistant_turn_is_appended_unchanged` | 原始内容（如思考块）保持不变 |
| `test_anthropic_provider_parses_blocks_and_keeps_raw_content` | 用假客户端测试适配器的解析，不需要网络 |

## 练习

1. 给每个工具定义加上 `strict: true`，想一想注册表里哪些检查就不需要了。
2. 给每个工具设重试上限：同一个工具连续出错两次后，停止并报告。
3. 增加一个可能返回大量文本的 `search_notes` 工具，再加上截断，并提示"请缩小查询范围"。
4. 为同一个 `LLMProvider` 协议写一个 `GeminiLLM` 或 `OpenAILLM` 适配器（见 [SDK 对比](/zh/agents/sdk-comparison)）。
5. 把 Anthropic 适配器改成流式输出，收到一段文本就打印一段。

下一步：[Agent 循环与 ReAct](/zh/agents/agent-loop-react) 和项目 [`03-react-agent`](/zh/projects/03-react-agent)。
