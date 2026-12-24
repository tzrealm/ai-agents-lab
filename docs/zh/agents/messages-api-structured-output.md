# Messages API 与结构化输出

> **一句话总结**：所有对话式 LLM API 都可以看成一个**无状态函数**：输入一串带角色的消息（外加系统提示词和工具定义），输出一条新的 assistant 消息和一个**停止原因**。对话历史归你管，每次调用都要完整重发。如果回答是给代码读的，而不是给人看的，就用 JSON Schema 约束的**结构化输出**，不要去解析自由文本。

## 背景与动机

Agent 是由一次次 API 调用搭起来的。在写循环之前，你得清楚一次调用要传入什么、会返回什么：模型实际"看到"了什么、为什么两次调用之间它会"忘事"、token 上限意味着什么、怎么区分完整的回答和被截断的回答。很多"Agent 行为很奇怪"的 bug，查到最后都是这些基础问题：历史没重发，把 `max_tokens` 截断的内容当成了最终答案，或者 JSON 格式稍有变化，正则就匹配不上了。

本文用 Anthropic 的 Messages API 举例；OpenAI 和 Google 的 API 结构相同，只是字段名不同（见 [SDK 对比](./sdk-comparison)）。

## 核心概念

### 请求：角色、系统提示词、内容块

一次 `POST /v1/messages` 请求包含：

| 字段 | 含义 |
|---|---|
| `model` | 使用哪个模型，例如 `claude-opus-5-5` |
| `system` | 系统提示词（System Prompt）：整段对话的角色、规则、输出风格 |
| `messages` | `user` / `assistant` 交替的轮次，第一条必须是 `user` |
| `max_tokens` | 本次回复最多能**输出**多少 token |
| `tools` | 可选的工具定义（见[工具调用](./tool-calling)） |

每条消息的 `content` 可以是字符串，也可以是一组**内容块**（content block）：`text`、`image`、`document`，用上工具后还有 `tool_use` 和 `tool_result`。带思考能力的模型还可能返回 `thinking` 块。一开始就要把 content 当作一个列表来处理，里面每个块都有自己的类型。如果代码默认 `content[0].text` 一定存在，那么一旦第一个块是工具调用或思考块，就会出错。

### 无状态：记忆靠你自己

API 在两次调用之间不保存任何对话状态。所谓"多轮对话"，是**你**把 assistant 的回复和下一条用户消息加到列表末尾，再把整个列表重新发一遍：

```mermaid
sequenceDiagram
    participant App as 应用
    participant API as Messages API
    App->>API: system + [user1]
    API-->>App: assistant1
    Note over App: 追加 assistant1 和 user2
    App->>API: system + [user1, assistant1, user2]
    API-->>App: assistant2
```

由此带来几点影响，值得记住：

- 每次调用都要为**全部**历史再付一次输入 token 的费用（提示词缓存能省钱，但不会让历史变短）。
- 跨会话的"记忆"需要你自己实现，见[上下文、状态与记忆](./context-state-memory)。
- 重发前你可以修改历史（裁剪、做摘要、插入内容），这正是[上下文工程](./context-engineering)和[上下文压缩](./context-compaction)的基础。现在有些厂商也可以在服务端保存对话状态，但还是先弄懂上面这种由客户端管理历史的方式。

### 其他厂商用的是别的接口

`POST /v1/messages` 是 Anthropic 的接口，不是通用标准。截至 2026 年 12 月，几家主要厂商的接口如下：

| 厂商 | 接口 | 说明 |
|---|---|---|
| Anthropic | `POST /v1/messages` | 相关接口：`/v1/messages/count_tokens`（计算 token 数）、`/v1/messages/batches`（批量处理） |
| OpenAI | `POST /v1/responses` | [官方推荐新项目使用](https://developers.openai.com/api/docs/guides/migrate-to-responses) |
| OpenAI | `POST /v1/chat/completions` | 较早的接口，仍受支持，很多厂商都兼容它的格式 |
| Google Gemini | `POST /v1beta/interactions` | [官方推荐新项目使用](https://ai.google.dev/gemini-api/docs/interactions-overview) |
| Google Gemini | `POST /v1beta/models/{model}:generateContent` | 最早的接口，仍受支持 |

有两点需要知道：

- **很多服务兼容别家的格式。** DeepSeek 同时提供 OpenAI 格式和 [Anthropic 格式](https://api-docs.deepseek.com/guides/anthropic_api/)的 API，[vLLM](https://docs.vllm.ai/en/latest/serving/online_serving/)、[Ollama](https://docs.ollama.com/api/anthropic-compatibility) 这类本地部署工具也是。切换时往往只要改 base URL、API key 和模型名。不过"兼容"通常不等于功能齐全，要查清楚哪些字段会被忽略或不支持。
- **有些 API 可以替你保存对话。** 用 Responses 时可以传 `previous_response_id`，用 Interactions 时可以传 `previous_interaction_id`，不用再重发历史。

核心思路是相通的：把消息、工具定义和参数发过去，模型返回文本或工具调用请求，你执行工具，再把结果传回去。学会一家的 API，换到别家主要是改字段名和消息格式。

### Token 与上限

模型读写的是 **token**（通常比单词更小的文本片段），不是字符。有两个上限需要关注：

- **上下文窗口（Context Window）**：模型单次调用最多能处理的 token 数，输入和输出加在一起算。目前 Claude 模型的窗口最大为 1M token，各模型的具体数字以[模型概览](https://platform.claude.com/docs/en/about-claude/models/overview)为准。
- **`max_tokens`**：你给本次输出设的上限。达到上限时，模型话没说完也会停下，`stop_reason` 为 `"max_tokens"`。

每次响应都会返回 `usage` 对象（`input_tokens`、`output_tokens`，以及缓存相关计数）。从一开始就把它记进日志，成本和延迟的情况都要靠它来看。计算 token 数请用厂商自己的计数接口，别拿别家的分词器估算。

### 采样参数

经典的采样参数有 `temperature`（随机性）、`top_p`（核采样）和 `top_k`。很多厂商仍然支持它们，但**较新的 Claude 模型会拒绝这些参数**：在 Claude Opus 4.7 及之后的模型上，传入这些参数会返回 400 错误；而 Anthropic API 的 `2026-10-21` 版本，对所有模型都会拒绝它们。在这些模型上，要改用提示词和 `effort` 设置（`output_config.effort`）来引导模型的行为。实用的原则是：不要指望靠低 temperature 来保证 Agent 的正确性，要靠清晰的指令、Schema 和校验。

### 停止原因

`stop_reason` 字段告诉你模型**为什么**停下。你的循环必须根据它的值分别处理，不要以为"收到响应"就等于"任务完成"。

| `stop_reason` | 含义 | 代码应该怎么做 |
|---|---|---|
| `end_turn` | 模型自然地结束了这一轮 | 使用回答 |
| `tool_use` | 模型希望你执行一个或多个工具 | 执行工具、回传结果、再次调用 |
| `max_tokens` | 输出达到了 `max_tokens` 上限 | 当作被截断处理：调高上限、让它续写，或报告问题 |
| `stop_sequence` | 模型输出了你自定义的停止序列 | 按你自己的约定处理 |
| `pause_turn` | 服务端工具运行太久，这一轮暂停了 | 把内容回传，让它继续 |
| `refusal` | 模型出于安全原因拒绝 | 不要把内容当答案解析；查看 `stop_details`，显示备用的提示信息 |

OpenAI 和 Gemini 的字段名不同（例如 `finish_reason`），但分类大体一致。

### 结构化输出

如果回答要交给程序处理，自由文本就容易出问题。**结构化输出**（Structured Output）会约束生成过程，保证响应是合法的 JSON，并且符合你给的 Schema。

Anthropic API 上有两个互补的功能（[文档](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)）：

| 功能 | 位置 | 保证什么 |
|---|---|---|
| JSON 输出 | `output_config: {"format": {"type": "json_schema", "schema": {...}}}` | 响应文本是符合 Schema 的 JSON |
| 严格工具调用（strict tool use） | 工具定义上的 `"strict": true` | 工具调用的参数符合该工具的 `input_schema` |

Python SDK 用 `client.messages.parse()` 封装了 JSON 输出：把一个 Pydantic 模型传给 `output_format`，SDK 会把它转成 Schema，通过 `output_config.format` 发送，再校验返回内容，最后把带类型的对象放在 `response.parsed_output` 中。

Schema 有一些限制。根据文档，不支持递归 Schema、`oneOf`（改用 `anyOf`）和 `not`；对象需要 `additionalProperties: false`；`minimum`、`maxLength` 这类数值/长度约束，API 不会强制执行，SDK 的辅助函数会把它们挪到字段描述里，并在客户端校验。

其他厂商也有同样的功能，只是名字不同，例如 OpenAI 风格的 `response_format`，可以带上 JSON Schema。概念是通用的，但各家支持哪些 Schema 写法并不一样，要查各自的文档。

## 代码示例

用 Anthropic Python SDK 提取带类型的数据（仅作示意；完整、带测试的循环见[项目](/zh/projects/02-tool-calling-loop)）：

```python
import anthropic
from pydantic import BaseModel


class Ticket(BaseModel):
    title: str
    priority: str          # tip: use Literal["low", "medium", "high"] for an enum
    components: list[str]


client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY

response = client.messages.parse(
    model="claude-opus-5-5",
    max_tokens=16000,
    system="You turn bug reports into tickets.",
    messages=[{"role": "user", "content": "Login page crashes on Safari, very urgent, auth + UI."}],
    output_format=Ticket,
)

if response.stop_reason == "end_turn":
    ticket = response.parsed_output     # a validated Ticket instance
    print(ticket.priority, ticket.components)
else:
    print("No usable answer:", response.stop_reason)  # max_tokens, refusal, ...
```

注意对 `stop_reason` 的检查：被截断或被拒绝的响应都不是有效回答，有没有 Schema 都一样。

## 常见误区

::: warning "模型记得我们上次聊过什么"
API 是无状态的。它之所以"记得"，是因为你的应用重发了历史，或者产品功能替你做了这件事。从列表里删掉一条消息，对模型来说这条消息就从没出现过。
:::

::: warning "在提示词里要求输出 JSON，再用正则解析"
只靠提示词要求输出 JSON，大多数时候都能行，问题恰恰在这里：它偶尔会失败，而且你猜不到会怎么失败（末尾多一行注释、外面包了 markdown 代码块、少一个字段）。请使用 Schema 约束的输出，而且仍然要做校验。
:::

::: warning "temperature=0 就能让 Agent 每次输出都一样"
即便在支持的模型上，低 temperature 也不能保证多次调用输出完全一致，而较新的 Claude 模型根本不接受这个参数。*测试*要想每次结果一致，靠的是假 LLM，而不是采样参数。
:::

::: warning "响应里有文字，就是完成的回答"
先看 `stop_reason`。`max_tokens` 的响应可能看起来没问题，其实话说到一半就被截断了；`tool_use` 的响应是一个请求，不是答案。
:::

::: warning "预填 assistant 消息就能强制输出格式"
旧的 Claude 模型允许你自己写 assistant 消息的开头（比如先写一个 `{`）。较新的模型遇到预填（prefill）会报错；请改用结构化输出，或在系统提示词里说明格式。
:::

## 讨论问题

- 你的 Agent 历史已有 200K token 而且还在增长。说出三种能控制每次调用成本的方法。它们各自会丢掉什么？
- 什么时候该用 JSON 输出，什么时候该用一个"假工具"（把它的参数 Schema 写成你想要的结构）？
- 生产环境中，哪些停止原因应该自动重试，哪些应该交给人处理？

## 参考资料

- Anthropic, [Messages API — Create a Message](https://platform.claude.com/docs/en/api/messages/create)
- Anthropic, [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- Anthropic, [Handling stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)
- Anthropic, [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- Anthropic, [Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting)
