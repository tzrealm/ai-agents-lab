# SDK 对比：Anthropic、OpenAI Agents SDK、Google genai

> **一句话总结**：这三个 SDK 的抽象程度不同。**Anthropic SDK** 是 Messages API 的轻量客户端，请求和响应都带类型，另外还有一个可选的 **tool runner**，能自动运行工具循环。**OpenAI Agents SDK** 是一个 Agent 框架：内置 `Agent`、`Runner`、工具、交接（Handoff，把对话转给另一个 Agent）、护栏（Guardrail，检查输入和输出）、会话和追踪。**Google Gen AI SDK**（`google-genai`）是 Gemini 的客户端，同时支持 Gemini Developer API 和 Vertex AI，也可以选择自动调用函数。怎么选，取决于循环的逻辑你想自己掌控多少。

## 背景与动机

亲手写过一遍[工具调用循环](./tool-calling)之后，下一个问题是：真实项目里该用什么？各家 SDK 的差别，主要不在模型*能做什么*，而在 SDK *替你规定了多少做法*：有的只给你请求/响应对象；有的直接给你一个 Agent 运行环境，多 Agent 怎么分工、记忆和可观测性怎么做，都有一套既定的方式。

抽象程度选得不合适，偏低偏高都有代价。太低，追踪和会话存储都得自己重写一遍；太高，等你需要控制上下文里的每个 token 时，框架的封装反而会碍事。本文对比三家主要厂商的 SDK，只写已经核实过的功能；LangGraph 这类框架见[框架概览与选型](./framework-survey)。

## 核心概念

### 各 SDK 所处的层次

```mermaid
flowchart TB
    A["原始 HTTP API"] --> B["客户端 SDK<br/>（类型化请求）"]
    B --> C["循环辅助工具<br/>（tool runner, AFC）"]
    C --> D["Agent 框架<br/>（Agent、交接）"]
    B -.- X["Anthropic SDK<br/>google-genai"]
    C -.- Y["Anthropic tool<br/>runner, genai AFC"]
    D -.- Z["OpenAI Agents SDK"]
```

### Anthropic SDK

官方客户端库（Python 为 `anthropic`；另有 TypeScript、Java、Go、Ruby、C#、PHP）封装了 [Messages API](./messages-api-structured-output)：

- **`client.messages.create(...)`**：发一次请求，返回带类型的响应；你逐个处理 `response.content` 中的块，并根据 `stop_reason` 决定下一步。
- **流式输出**：`client.messages.stream(...)`，并提供辅助方法来获取最终消息。
- **结构化输出**：`client.messages.parse(..., output_format=PydanticModel)` 返回 `parsed_output`；工具上可设 `strict: true`。
- **Tool runner（beta）**：给 Python 函数加上 `@beta_tool` 装饰器（根据函数签名和 docstring 生成 Schema），再调用 `client.beta.messages.tool_runner(...)`。遍历 runner 时会逐条得到消息，SDK 在背后执行工具、回传结果，直到模型完成（[文档](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)）。

```python
from anthropic import Anthropic, beta_tool

client = Anthropic()

@beta_tool
def get_weather(city: str) -> str:
    """Get the current weather for one city.

    Args:
        city: City name in English, e.g. "Paris".
    """
    return "18.5 °C, light rain"

runner = client.beta.messages.tool_runner(
    model="claude-opus-5-5",
    max_tokens=16000,
    tools=[get_weather],
    messages=[{"role": "user", "content": "Weather in Paris?"}],
)
for message in runner:   # one BetaMessage per model turn
    print(message.stop_reason)
```

它**没有提供 Agent 这一层封装**：没有交接、没有内置记忆、没有追踪界面。这是有意的：它是底层，供你在上面搭建自己的 Harness（运行时框架）。如果想开箱即用，Anthropic 另有一个独立产品 **Claude Agent SDK**，它把 Claude Code 的 Harness（内置文件/Shell 工具、权限、子 Agent）打包成了库，见[深入 Claude Code](./inside-claude-code)。

### OpenAI Agents SDK

一个优先支持 Python 的 Agent 框架（[文档](https://openai.github.io/openai-agents-python/)），由少量基本组件构成：

| 基本组件 | 作用 |
|---|---|
| `Agent` | 带有 `instructions`、`tools`、可选 `handoffs`、护栏和输出类型的 LLM |
| `Runner` | 运行 Agent 循环：`Runner.run(...)`（异步）或 `Runner.run_sync(...)` |
| 函数工具 | `@function_tool` 把 Python 函数变成工具；Schema 来自函数签名（借助 Pydantic）和 docstring |
| 托管工具 | 在 OpenAI 服务器上运行的工具，例如 `WebSearchTool`、`FileSearchTool`、`CodeInterpreterTool` |
| Agent 当作工具 | `agent.as_tool()` 让一个 Agent 调用另一个 Agent，并拿回结果 |
| 交接（Handoff） | 把对话交给另一个 Agent；在模型看来就是一个工具，例如 `transfer_to_refund_agent` |
| 护栏（Guardrail） | 校验输入和输出（输入护栏用在第一个 Agent 上，输出护栏用在最后一个上） |
| 会话（Session） | 持久保存对话历史，多次运行之间都能用 |
| 追踪（Tracing） | **默认开启**；记录 LLM 生成、工具调用、交接、护栏；可用 `OPENAI_AGENTS_DISABLE_TRACING=1` 全局关闭，也可以只关闭某一次运行 |

```python
from agents import Agent, Runner, function_tool

@function_tool
def get_weather(city: str) -> str:
    """Get the current weather for one city."""
    return "18.5 °C, light rain"

agent = Agent(name="Assistant", instructions="Be concise.", tools=[get_weather])
result = Runner.run_sync(agent, "Weather in Paris?")
print(result.final_output)
```

它默认使用 OpenAI 的 Responses API，也支持 Chat Completions；还可以通过自定义 `ModelProvider`、OpenAI 兼容端点，或 LiteLLM / Any-LLM 适配器接入其他厂商（文档把这些适配器标为 beta，只尽力支持，不作保证）。它和另外两个 SDK 差别最大的地方是交接和护栏，可以借此提前了解[多 Agent 模式](./single-vs-multi-agent)。

### Google Gen AI SDK（`google-genai`）

Gemini 的统一 Python SDK（[文档](https://googleapis.github.io/python-genai/)）：

- **一个客户端，两种后端**：`genai.Client(api_key=...)` 对应 Gemini Developer API；也可以指定项目和区域，创建 Google Cloud（Vertex AI）客户端。目前 SDK 文档里的写法是 `genai.Client(enterprise=True, project=..., location=...)`，部分示例和旧代码使用 `vertexai=True`。
- **`client.models.generate_content(model=..., contents=..., config=types.GenerateContentConfig(...))`**：核心调用。
- **函数调用**：用 `types.FunctionDeclaration` 声明工具，再放进 `types.Tool`；或者直接把 Python 函数放进 `config.tools`。
- **自动函数调用（Automatic Function Calling, AFC）**：传入 Python 函数时，SDK 会替你调用它们并回传结果，最多 `maximum_remote_calls` 次（默认 10）。也可以用 `types.AutomaticFunctionCallingConfig(disable=True)` 关掉它，自己读取 `response.function_calls`。
- **调用模式**：`types.FunctionCallingConfig(mode=...)`：`AUTO`（默认）、`ANY`（必须调用）、`NONE`，以及 `VALIDATED`（可以调用函数，也可以回复文本，并且强制符合 Schema），见 [Vertex AI 文档](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)。
- **结构化输出**：`GenerateContentConfig(response_mime_type="application/json", response_schema=PydanticModel)`（或用 `response_json_schema` 直接传 JSON Schema）；结果从 `response.parsed` 读取。
- **回传结果**：`types.Part.from_function_response(name=..., response={...})`；并行调用时，所有结果要在同一轮里一起返回。

和 Anthropic SDK 一样，它是"客户端 + 循环辅助工具"，而不是 Agent 框架。

### 并排对比

| | Anthropic SDK | OpenAI Agents SDK | Google genai |
|---|---|---|---|
| 层次 | API 客户端 + tool runner | Agent 框架 | API 客户端 + 自动调用 |
| 核心调用 | `messages.create` | `Runner.run(agent, input)` | `models.generate_content` |
| 把函数变成工具 | `@beta_tool` | `@function_tool` | 直接把函数放进 `tools` |
| 自动循环 | `tool_runner`（beta） | 始终自动（由 `Runner` 负责） | AFC，传入 Python 函数时默认开启 |
| 结果配对 | `tool_use_id` | 由 SDK 处理 | 函数名 / 顺序（新模型支持 id） |
| 结构化输出 | `messages.parse`、`output_config.format` | Agent 的 `output_type` | `response_schema` / `response_json_schema` |
| 多 Agent | 自己实现 | 交接、Agent 当作工具 | 自己实现 |
| 多次运行之间的记忆 | 自己实现 | 会话（Sessions） | 自己实现 |
| 追踪 | 支持 OpenTelemetry 埋点；没有内置面板 | 内置，默认开启 | SDK 未内置（待核实） |
| 模型选择 | Claude（也可通过云平台） | 默认 OpenAI，可通过适配器接其他 | Gemini |

### 怎么选

| 如果你…… | 建议先用 |
|---|---|
| 想学透协议，或需要完全掌控上下文和每一次请求 | 纯客户端（Anthropic SDK 或 `google-genai`）+ 自己的循环 |
| 想在 Claude 上快速用上工具循环，还要能在每一轮插入自己的处理 | Anthropic tool runner |
| 需要现成的多 Agent 分工、护栏、会话和追踪 | OpenAI Agents SDK |
| 在用 Google Cloud，或需要 Gemini 模型 | `google-genai`（企业场景用 Vertex AI 后端） |
| 必须同时支持多家厂商 | 自己定义一个简单的 provider 接口，给每个 SDK 写一个适配器 |

对本 wiki 的项目，建议这样做：先亲手写一遍循环，等你能说清楚具体需要辅助工具或框架的哪个功能时，再引入它。

## 代码示例

定义同一个工具，三家的写法不同，但*概念*完全一样（名字、描述、带类型的参数）：

```python
# Anthropic: raw definition (or @beta_tool)
{"name": "get_weather", "description": "...", "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}

# OpenAI Agents SDK: decorated function
@function_tool
def get_weather(city: str) -> str: ...

# google-genai: plain function passed as a tool
client.models.generate_content(model="<gemini-model>", contents="Weather in Paris?",
                               config=types.GenerateContentConfig(tools=[get_weather]))
```

所以 [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) 项目中的 `LLMProvider` 接口才这么小：换厂商只需换适配器，不用改循环。

## 常见误区

::: warning "Anthropic 的 tool runner 就是 Claude Agent SDK"
它们是不同的包。tool runner 包含在普通的 `anthropic` SDK 里，循环调用的是*你自己*定义的工具；Claude Agent SDK 则是把 Claude Code 的 Harness 做成了库，自带内置工具。
:::

::: warning "用了 Agent 框架，就不需要理解循环"
平时框架会把循环藏起来，可一旦出了问题（达到步数上限、结果格式错误、上下文溢出），你就必须知道底层发生了什么，才能调试。
:::

::: warning "自动函数调用是免费的"
每自动调用一轮，就多一次模型调用，而且输入是完整的历史。要设上限，并记录它做了什么。
:::

::: warning "选了 SDK 就锁定了模型"
大多不会。Agents SDK 能通过适配器接其他厂商；你也可以在自己的代码里加一个简单的 provider 接口，切换起来就很容易。真正难换的，其实是针对某个模型调好的提示词和工具描述。
:::

## 讨论问题

- 假设要做一个客服机器人，遇到难题会转给专家处理。你会先用交接，还是自己写路由？为什么？
- 追踪默认开启并把数据发到厂商的面板，你失去了什么，又得到了什么？
- 你的团队同时用两家模型厂商。和厂商相关的代码，应该隔离在哪一层？

## 参考资料

- Anthropic, [Tool runner (SDK)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)
- Anthropic, [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- OpenAI, [Agents SDK documentation](https://openai.github.io/openai-agents-python/)——参见 [Tools](https://openai.github.io/openai-agents-python/tools/)、[Handoffs](https://openai.github.io/openai-agents-python/handoffs/)、[Tracing](https://openai.github.io/openai-agents-python/tracing/)、[Models](https://openai.github.io/openai-agents-python/models/)
- Google, [Google Gen AI Python SDK](https://googleapis.github.io/python-genai/)
- Google Cloud, [Function calling (Vertex AI)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)
