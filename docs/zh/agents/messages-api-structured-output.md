# Messages API 与结构化输出

> **一句话总结**：所有对话式 LLM API 本质上都是一个**无状态函数**：输入一串带角色的消息（外加系统提示词和工具定义），输出一条新的 assistant 消息和一个**停止原因**。对话历史归你管，每次调用都要完整重发。当读取回答的是代码而不是人时，就该用 JSON Schema 约束的**结构化输出**，而不是去解析自由文本。

## 背景与动机

Agent 是由一次次 API 调用搭起来的。在写循环之前，你得清楚一次调用到底吃进什么、吐出什么：模型实际"看到"了什么、为什么两次调用之间它会"忘事"、token 上限意味着什么、怎么区分一个完整的回答和一个被截断的回答。很多"Agent 行为很诡异"的 bug，追到最后都是这些基础问题——历史没重发、把 `max_tokens` 截断当成了最终答案、或者 JSON 格式稍有变化正则就挂了。

本文用 Anthropic 的 Messages API 举例；OpenAI 和 Google 的 API 结构相同，只是字段名不同（见 [SDK 对比](./sdk-comparison)）。

## 核心概念

### 请求：角色、系统提示词、内容块

一次 `POST /v1/messages` 请求包含：

| 字段 | 含义 |
|---|---|
| `model` | 使用哪个模型，例如 `claude-opus-5-5` |
| `system` | 系统提示词（System Prompt）：整段对话的角色、规则、输出风格 |
| `messages` | `user` / `assistant` 交替的轮次，第一条必须是 `user` |
| `max_tokens` | 本次回复**输出** token 的硬上限 |
| `tools` | 可选的工具定义（见[工具调用](./tool-calling)） |

每条消息的 `content` 可以是字符串，也可以是一组**内容块（content block）**——`text`、`image`、`document`，用上工具后还有 `tool_use` 和 `tool_result`。带思考能力的模型还可能返回 `thinking` 块。从第一天起就把 content 当作"带类型的块列表"来处理；假设 `content[0].text` 一定存在的代码，一旦第一个块是工具调用或思考块就会出错。

### 无状态：记忆靠你自己

API 在两次调用之间不保存任何对话状态。所谓"多轮对话"，是**你**把 assistant 的回复和下一条用户消息追加进列表，再把整个列表重新发一遍：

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

值得记住的几点后果：

- 每次调用都要为**全部**历史再付一次输入 token 的费用（提示词缓存能降低成本，但不会减小体积）。
- 跨会话的"记忆"需要你自己构建——见[上下文、状态与记忆](./context-state-memory)。
- 重发前你可以编辑历史（裁剪、摘要、注入），这正是[上下文工程](./context-engineering)和[上下文压缩](./context-compaction)的基础。有些厂商现在也提供服务端保存对话状态的选项，但先把上面这种客户端模型理解透。

### Token 与上限

模型读写的是 **token**（子词片段），不是字符。有两个上限需要关注：

- **上下文窗口（Context Window）**：单次调用能处理的输入 + 输出 token 总量上限。当前 Claude 模型标称最多 1M token，具体数字以[模型概览](https://platform.claude.com/docs/en/about-claude/models/overview)为准。
- **`max_tokens`**：你给本次输出设的上限。触顶时生成会在半路停下，`stop_reason` 为 `"max_tokens"`。

每次响应都会返回 `usage` 对象（`input_tokens`、`output_tokens`，以及缓存相关计数）。从一开始就把它记进日志——这是你观察成本和延迟的信号。数 token 请用厂商自己的计数接口，别拿别家的分词器估算。

### 采样参数

经典的采样参数有 `temperature`（随机性）、`top_p`（核采样）和 `top_k`。很多厂商仍然支持它们，但**较新的 Claude 模型会拒绝这些参数**：在 Claude Opus 4.7 及之后的模型上传入它们会返回 400 错误，而 Anthropic API 的 `2026-10-21` 版本对所有模型都会拒绝。在这些模型上，要靠提示词和 `effort` 设置（`output_config.effort`）来引导行为。实用原则：不要把 Agent 的正确性建立在低 temperature 上，而要建立在清晰的指令、Schema 和校验上。

### 停止原因

`stop_reason` 字段告诉你模型**为什么**停下。你的循环必须根据它分支处理——永远不要以为"收到响应"就等于"任务完成"。

| `stop_reason` | 含义 | 代码应该怎么做 |
|---|---|---|
| `end_turn` | 模型自然地结束了这一轮 | 使用回答 |
| `tool_use` | 模型希望你执行一个或多个工具 | 执行、回传结果、再次调用 |
| `max_tokens` | 输出达到了 `max_tokens` 上限 | 视为被截断：调高上限、续写或上报 |
| `stop_sequence` | 生成了自定义停止序列 | 按你的协议处理 |
| `pause_turn` | 服务端长时间运行的工具轮次被暂停 | 把内容回传，让它继续 |
| `refusal` | 模型出于安全原因拒绝 | 不要把内容当答案解析；查看 `stop_details`，展示兜底信息 |

OpenAI 和 Gemini 的字段名不同（例如 `finish_reason`），但分类大体一致。

### 结构化输出

当回答由程序消费时，自由文本就是隐患。**结构化输出（Structured Output）**会约束生成过程，保证响应是符合你给定 Schema 的合法 JSON。

Anthropic API 上有两个互补的功能（[文档](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)）：

| 功能 | 位置 | 保证什么 |
|---|---|---|
| JSON 输出 | `output_config: {"format": {"type": "json_schema", "schema": {...}}}` | 响应文本是符合 Schema 的 JSON |
| 严格工具调用（strict tool use） | 工具定义上的 `"strict": true` | 工具调用的入参符合该工具的 `input_schema` |

Python SDK 用 `client.messages.parse()` 封装了 JSON 输出：把一个 Pydantic 模型作为 `output_format` 传进去，SDK 会把它转成 Schema、作为 `output_config.format` 发送、校验返回内容，并把类型化的对象放在 `response.parsed_output` 中。

Schema 有一些限制：按文档，不支持递归 Schema、`oneOf`（改用 `anyOf`）和 `not`；对象需要 `additionalProperties: false`；`minimum`、`maxLength` 这类数值/长度约束 API 不会强制执行——SDK 的辅助函数会把它们挪进字段描述里，并在客户端校验。

其他厂商用不同的名字提供同样的思路——例如 OpenAI 风格的、带 JSON Schema 的 `response_format`。概念是通用的，但各家支持的 Schema 子集不同，要查各自的文档。

## 代码示例

用 Anthropic Python SDK 做一次类型化抽取（示意用；完整、带测试的循环见[项目](/zh/projects/02-tool-calling-loop)）：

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
API 是无状态的。它"记得"，是因为你的应用（或产品功能）把历史重发了。从列表里删掉一条消息，模型就从未见过它。
:::

::: warning "在提示词里要求输出 JSON，再用正则解析"
只靠提示词要 JSON 大多数时候能行，问题恰恰在这里——它偶尔会以无法预料的方式失败（多一行注释、包了 markdown 代码块、少一个字段）。用 Schema 约束的输出，并且依然要校验。
:::

::: warning "temperature=0 就能让 Agent 变得确定"
即便在支持的模型上，低 temperature 也不能保证多次调用输出完全一致，而较新的 Claude 模型根本不接受这个参数。*测试*里的确定性来自假 LLM，而不是采样参数。
:::

::: warning "响应里有文字，就是完成的回答"
先看 `stop_reason`。`max_tokens` 的响应可能看起来很像样，却在句子中间被截断；`tool_use` 的响应是一个请求，不是答案。
:::

::: warning "预填 assistant 消息来强制格式"
旧的 Claude 模型允许你自己写 assistant 消息的开头（比如先写一个 `{`）。较新的模型对预填（prefill）会返回错误；请改用结构化输出或系统提示词中的指令。
:::

## 讨论问题

- 你的 Agent 历史已有 200K token 而且还在增长。有哪三种方法能让每次调用的成本可控？各自会丢掉什么？
- 什么时候该用 JSON 输出，什么时候该用一个"假工具"（其入参 Schema 就是你想要的结构）？反过来呢？
- 生产环境中，哪些停止原因应该自动重试，哪些应该交给人处理？

## 参考资料

- Anthropic, [Messages API — Create a Message](https://platform.claude.com/docs/en/api/messages/create)
- Anthropic, [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- Anthropic, [Handling stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)
- Anthropic, [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- Anthropic, [Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting)
