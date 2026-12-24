# 工具调用全流程

> **一句话总结**：模型自己从不执行任何东西。它只返回一个结构化的**请求**（`tool_use`：名字、id 和 JSON 参数），由*你的代码*执行工具，再回传一个带相同 id 的 `tool_result`。只要 `stop_reason` 是 `"tool_use"`，就重复这个过程。关键是把这些细节处理对：每个调用都有回应，id 一一对应，并行结果放进同一条消息，失败用 `is_error` 告诉模型。做到这些，你就掌握了所有 Agent 的核心。

## 背景与动机

LLM 本身只能生成文本。工具调用（Tool Calling，也叫*函数调用* Function Calling）是一套协议，让它能真正做事：查资料、做计算、写文件、调 API。有了它，才能把[什么是 Agent](./what-is-an-agent) 里"思考 → 行动 → 观察"的循环变成真正的代码。

这个协议很简单，但很严格。实际出问题的，大多是衔接用的代码，而不是模型：三个并行调用漏回了一个结果，结果拆成了多条消息，出了异常没告诉模型、直接中断了循环，或者循环没有步数上限。本文会完整走一遍调用流程，并讲清楚必须遵守的规则。配套实践项目 [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) 实现了其中每一部分，并带有测试。

## 核心概念

### 一次完整的调用

```mermaid
sequenceDiagram
    participant App as 你的代码
    participant LLM as 模型 API
    participant T as 工具
    App->>LLM: messages + tools
    LLM-->>App: tool_use (id, name, input)<br/>stop_reason = tool_use
    App->>T: 执行 name(input)
    T-->>App: 输出或错误
    App->>LLM: tool_result（相同 id）
    LLM-->>App: 最终文本<br/>stop_reason = end_turn
```

### 1. 定义工具

工具定义有三个必填部分（[Anthropic：定义工具](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)）：

| 字段 | 作用 |
|---|---|
| `name` | 模型调用工具时用的名字，必须匹配 `^[a-zA-Z0-9_-]{1,128}$` |
| `description` | 用平实的文字说明：做什么、什么时候用、返回什么、有哪些限制 |
| `input_schema` | 参数的 JSON Schema |

```json
{
  "name": "get_weather",
  "description": "Get the current weather for one city. Returns temperature in Celsius and a short condition.",
  "input_schema": {
    "type": "object",
    "properties": {"city": {"type": "string", "description": "City name, e.g. 'Paris'"}},
    "required": ["city"]
  }
}
```

模型只能看到这三个字段，看不到你的实现代码。怎么把它们写好，见[写出模型好用的工具](./tool-design)。

### 2. 模型发起请求：`tool_use`

如果模型认为用工具有帮助，响应的 `stop_reason` 就会是 `"tool_use"`，并带有一个或多个 `tool_use` 块，前面常常还有一段文字：

```json
{
  "role": "assistant",
  "stop_reason": "tool_use",
  "content": [
    {"type": "text", "text": "Let me check both cities."},
    {"type": "tool_use", "id": "toolu_01A", "name": "get_weather", "input": {"city": "Paris"}},
    {"type": "tool_use", "id": "toolu_01B", "name": "get_weather", "input": {"city": "Tokyo"}}
  ]
}
```

`tool_choice` 控制模型会不会调用工具：`auto`（默认，由模型决定）、`none`（不调用），部分模型还支持用 `any` / `tool` 强制调用。注意，最新的 Claude 模型（例如 Claude Opus 5.5）不接受 `any`/`tool` 强制调用，会返回 400。请改用 `auto` 加上清晰的指令；如果只是想拿到 JSON，就用结构化输出。

### 3. 你执行并回复：`tool_result`

把 assistant 消息**原样**加到历史末尾，执行每个工具，然后发送**一条** user 消息，里面为每个 `tool_use` 放一个对应的 `tool_result`：

```json
{
  "role": "user",
  "content": [
    {"type": "tool_result", "tool_use_id": "toolu_01A", "content": "Paris: 18.5 °C, light rain"},
    {"type": "tool_result", "tool_use_id": "toolu_01B", "content": "Tokyo: 24 °C, sunny"}
  ]
}
```

规则如下（[Anthropic：处理工具调用](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)）：

| 规则 | 原因 |
|---|---|
| 每个 `tool_use` 都要有且只有一个 `tool_result`，`tool_use_id` 要对得上，工具失败了也要回 | 有 id 没得到回应，API 就会报错 |
| assistant 发出工具调用后，**紧接着的**那条 user 消息就必须带上结果 | 调用和回应之间不能插入任何消息 |
| 这条消息里 `tool_result` 块要排在**最前面**，文字只能放在它们之后 | 结果前面有文字会被拒绝 |
| 下一次请求带上同样的 `tools` | 模型可能还要再调用工具 |
| assistant 内容原样追加 | 其中可能有你的代码不处理、但必须回传的块，例如思考块 |

### 并行工具调用

一次响应里可能有多个 `tool_use` 块，也就是模型想同时做几个互不依赖的查询。你可以并发执行它们，但**必须把所有结果放进同一条 user 消息一起返回**，而且结果前面不能有文字。Anthropic 的排错指南提到，如果结果格式不对（例如拆成多条 user 消息），Claude 就会"学会"不再并行调用。如果你的工具不能同时运行，可以在 `tool_choice` 里设置 `disable_parallel_tool_use: true`。结果顺序最好与调用一致，但真正负责配对的是 id。Gemini 也有同样的规则：所有函数的结果要在同一轮里一起返回（[Vertex AI 函数调用](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)）。

### 错误是结果，不是异常

工具执行失败时（输入不对、不认识这个城市、超时），照常发送 `tool_result`，设置 `"is_error": true`，并在消息里说明出了什么问题、*接下来可以怎么做*。这样模型就能改正输入再试，或者向用户解释失败原因。如果让循环崩溃，Agent 之前做的工作就全丢了；如果不声不响地丢掉结果，又违反了协议。模型可能会反复重试，所以一定要限制步数。

### 严格 Schema

不加约束时，模型*通常*能给出合法的参数。在工具上设置 `"strict": true`（Schema 中同时要有 `additionalProperties: false` 和 `required`），API 就会保证 `tool_use.input` 符合 `input_schema`（[严格工具调用](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)）。自己的校验还是要保留：成本很低，而且能查出 Schema 管不到的语义错误（比如你没有这个城市的数据）。

### 流式输出概览

开启流式输出（Streaming）后，响应会通过服务器推送事件（SSE）分段返回：先是 `message_start`，然后每个块依次是 `content_block_start` → 若干 `content_block_delta` → `content_block_stop`，最后是 `message_delta`（带有 `stop_reason` 和用量）和 `message_stop`。文本放在 `text_delta` 里；工具参数放在 `input_json_delta` 里，每次只有一小段 JSON，要一直拼接到这个块结束。SDK 提供了辅助方法，可以帮你拼出最终消息。只有这个块已经接收完整、停止原因也不是 `max_tokens` 时，才能执行工具。

### 循环在什么时候结束

| `stop_reason` | 循环该做什么 |
|---|---|
| `tool_use` | 执行、追加结果、再次调用 |
| `end_turn` | 完成，返回文本 |
| `max_tokens` | 被截断：不要执行不完整的工具调用；报告问题，或调高上限重试 |
| `refusal` | 停止，显示备用的提示信息 |
| 达到步数上限 | 停止：模型一直没能完成任务 |

## 代码示例

下面用 Anthropic SDK 简单写出项目里的核心循环（完整代码见[项目页](/zh/projects/02-tool-calling-loop)）：

```python
messages = [{"role": "user", "content": prompt}]
for step in range(max_steps):
    response = client.messages.create(
        model="claude-opus-5-5", max_tokens=16000,
        system=system, tools=tool_definitions, messages=messages,
    )
    messages.append({"role": "assistant", "content": response.content})  # unchanged

    if response.stop_reason != "tool_use":
        break  # end_turn, max_tokens, refusal: handle each explicitly

    results = []
    for block in response.content:
        if block.type == "tool_use":
            output, failed = run_tool(block.name, block.input)  # never raises
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": failed})
    messages.append({"role": "user", "content": results})  # ALL results, ONE message
```

如果不想自己写这个循环，Anthropic SDK 的 tool runner 可以替你完成，见 [SDK 对比](./sdk-comparison)。不过，想弄清 runner 背后做了什么，最好的办法还是亲手写一遍。

## 常见误区

::: warning "工具是模型执行的"
对客户端工具来说，模型只发出请求。要不要执行、怎么执行、用什么权限执行，都由你的代码决定，安全检查也正该放在这里（见[权限与沙箱](./permissions-sandboxing)）。
:::

::: warning "并行结果谁先好就先发谁"
assistant 同一轮发出的调用，结果要全部放进**一条** user 消息。如果拆成多条，模型在后面的对话里就更少并行调用工具。
:::

::: warning "工具抛异常就让它往上抛"
应该用带 `is_error: true` 的 `tool_result` 告诉模型，并说明可以怎么解决。模型往往很擅长自己改正，前提是你让它看到错误。
:::

::: warning "工具结果是可信数据"
工具输出里常常有来自网页、邮件、文件的文本，这些内容不受你控制，里面可能藏着提示词注入（Prompt Injection）。要把它当作不可信输入（见[安全](./security)）。
:::

## 讨论问题

- 模型连续五次调用同一个失败的工具。你的循环该怎么办？这段逻辑放在哪里？
- 你的哪些工具可以安全地并行执行，哪些必须一个一个执行？
- 如果响应在某个 `tool_use` 块中间因 `max_tokens` 停下，模型到底请求了什么操作？

## 参考资料

- Anthropic, [Tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- Anthropic, [Define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)
- Anthropic, [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Anthropic, [Parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)
- Anthropic, [Strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)
- Anthropic, [Streaming messages](https://platform.claude.com/docs/en/build-with-claude/streaming)
- Google Cloud, [Function calling (Vertex AI)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)
