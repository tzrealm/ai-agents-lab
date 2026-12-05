# SDK 对比：Anthropic、OpenAI Agents SDK、Google genai

> **一句话总结**：这三个 SDK 处在不同的抽象高度。**Anthropic SDK** 是 Messages API 的轻量类型化客户端，外加一个可选的、能自动跑工具循环的 **tool runner**。**OpenAI Agents SDK** 是一个 Agent 框架：内置 `Agent`、`Runner`、工具、交接（handoff）、护栏（guardrail）、会话和追踪。**Google Gen AI SDK**（`google-genai`）是 Gemini 的客户端，同时支持 Gemini Developer API 和 Vertex AI，并可选自动函数调用。怎么选，取决于你想自己掌控多少循环逻辑。

## 背景与动机

亲手写过一遍[工具调用循环](./tool-calling)之后，下一个问题是：真实项目里该用什么？各家 SDK 的差别主要不在模型*能做什么*，而在*强加了多少结构*：有的只给你请求/响应对象，有的直接给你一个 Agent 运行时，对多 Agent 委派、记忆和可观测性都有自己的主张。

抽象高度选错了，两头都要付代价——太低，你得自己重造追踪和会话存储；太高，当你需要掌控上下文里每个 token 时，就得和抽象层较劲。本文只基于已核实的功能对比三家厂商的 SDK；LangGraph 这类框架层的选择见[框架综述](./framework-survey)。

## 核心概念

### 各 SDK 所处的层次

```mermaid
flowchart TB
    A["原始 HTTP API"] --> B["客户端 SDK<br/>（类型化请求）"]
    B --> C["循环辅助<br/>（runner, AFC）"]
    C --> D["Agent 框架<br/>（agent, handoff）"]
    B -.- X["Anthropic SDK<br/>google-genai"]
    C -.- Y["Anthropic tool<br/>runner, genai AFC"]
    D -.- Z["OpenAI Agents SDK"]
```

### Anthropic SDK

官方客户端库（Python 为 `anthropic`；另有 TypeScript、Java、Go、Ruby、C#、PHP）封装了 [Messages API](./messages-api-structured-output)：

- **`client.messages.create(...)`**——一次请求，类型化响应；你遍历 `response.content` 中的块，并根据 `stop_reason` 分支。
- **流式**——`client.messages.stream(...)`，附带收集最终消息的辅助方法。
- **结构化输出**——`client.messages.parse(..., output_format=PydanticModel)` 返回 `parsed_output`；工具上可设 `strict: true`。
- **Tool runner（beta）**——用 `@beta_tool` 装饰 Python 函数（根据函数签名和 docstring 生成 Schema），再调用 `client.beta.messages.tool_runner(...)`；遍历 runner 时会逐条产出消息，SDK 在背后执行工具、回传结果，直到模型完成（[文档](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)）。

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

这里**没有 Agent 抽象**：没有交接、没有内置记忆、没有追踪界面。这正是它的定位——它是你搭建自己 Harness 的那一层。Anthropic"开箱即用"的选项是另一个独立产品 **Claude Agent SDK**，它把 Claude Code 的 Harness（内置文件/Shell 工具、权限、子 Agent）打包成了库；见[深入 Claude Code](./inside-claude-code)。

### OpenAI Agents SDK

一个以 Python 为先的 Agent 框架（[文档](https://openai.github.io/openai-agents-python/)），围绕少量原语构建：

| 原语 | 作用 |
|---|---|
| `Agent` | 带有 `instructions`、`tools`、可选 `handoffs`、护栏和输出类型的 LLM |
| `Runner` | 运行 Agent 循环：`Runner.run(...)`（异步）或 `Runner.run_sync(...)` |
| 函数工具 | `@function_tool` 把 Python 函数变成工具；Schema 来自函数签名（借助 Pydantic）和 docstring |
| 托管工具 | 在 OpenAI 一侧运行的工具，例如 `WebSearchTool`、`FileSearchTool`、`CodeInterpreterTool` |
| Agent 作为工具 | `agent.as_tool()` 让一个 Agent 调用另一个并拿回结果 |
| 交接（Handoff） | 把对话委派给另一个 Agent；对模型来说表现为一个工具，例如 `transfer_to_refund_agent` |
| 护栏（Guardrail） | 校验输入和输出（输入护栏作用于第一个 Agent，输出护栏作用于最后一个） |
| 会话（Session） | 跨多次运行保存对话历史的持久化记忆层 |
| 追踪（Tracing） | **默认开启**；记录 LLM 生成、工具调用、交接、护栏；可用 `OPENAI_AGENTS_DISABLE_TRACING=1` 或按单次运行关闭 |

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

它默认使用 OpenAI 的 Responses API，也支持 Chat Completions；还可以通过自定义 `ModelProvider`、OpenAI 兼容端点，或 LiteLLM / Any-LLM 适配器（文档标注为尽力支持的 beta）接入其他厂商。交接和护栏是它与另外两者差别最大的地方——可以看作[多 Agent 模式](./single-vs-multi-agent)的预览。

### Google Gen AI SDK（`google-genai`）

Gemini 的统一 Python SDK（[文档](https://googleapis.github.io/python-genai/)）：

- **一个客户端，两种后端**——`genai.Client(api_key=...)` 对应 Gemini Developer API；也可以创建带项目和区域的 Google Cloud（Vertex AI）客户端。当前 SDK 文档写法是 `genai.Client(enterprise=True, project=..., location=...)`，部分示例和旧代码使用 `vertexai=True`。
- **`client.models.generate_content(model=..., contents=..., config=types.GenerateContentConfig(...))`**——核心调用。
- **函数调用**——用 `types.FunctionDeclaration` 放进 `types.Tool` 来声明工具，或者直接把 Python 函数放进 `config.tools`。
- **自动函数调用（Automatic Function Calling, AFC）**——传入 Python 函数时，SDK 会替你调用它们并回传结果，最多 `maximum_remote_calls` 次（默认 10）；用 `types.AutomaticFunctionCallingConfig(disable=True)` 关闭后，自己读取 `response.function_calls`。
- **调用模式**——`types.FunctionCallingConfig(mode=...)`：`AUTO`（默认）、`ANY`（必须调用）、`NONE`，以及 `VALIDATED`（调用或回复文本，且强制符合 Schema），见 [Vertex AI 文档](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)。
- **结构化输出**——`GenerateContentConfig(response_mime_type="application/json", response_schema=PydanticModel)`（或用 `response_json_schema` 传原始 JSON Schema）；读取 `response.parsed`。
- **回传结果**——`types.Part.from_function_response(name=..., response={...})`；并行调用时，所有响应要在同一轮里一起返回。

和 Anthropic SDK 一样，它是"客户端 + 循环辅助"，而不是 Agent 框架。

### 并排对比

| | Anthropic SDK | OpenAI Agents SDK | Google genai |
|---|---|---|---|
| 层次 | API 客户端 + tool runner | Agent 框架 | API 客户端 + 自动调用 |
| 核心调用 | `messages.create` | `Runner.run(agent, input)` | `models.generate_content` |
| 从函数生成工具 | `@beta_tool` | `@function_tool` | 直接把函数放进 `tools` |
| 自动循环 | `tool_runner`（beta） | 始终如此（由 `Runner` 负责） | AFC，传入 Python 函数时默认开启 |
| 结果配对 | `tool_use_id` | 由 SDK 处理 | 函数名 / 顺序（新模型支持 id） |
| 结构化输出 | `messages.parse`、`output_config.format` | Agent 的 `output_type` | `response_schema` / `response_json_schema` |
| 多 Agent | 自己实现 | 交接、Agent 作为工具 | 自己实现 |
| 跨运行记忆 | 自己实现 | Sessions | 自己实现 |
| 追踪 | OpenTelemetry 埋点；无内置面板 | 内置，默认开启 | SDK 未内置（待核实） |
| 模型选择 | Claude（也可通过云平台） | 默认 OpenAI，可通过适配器接其他 | Gemini |

### 怎么选

| 如果你…… | 从这里开始 |
|---|---|
| 想学透协议，或需要完全掌控上下文和每一次请求 | 纯客户端（Anthropic SDK 或 `google-genai`）+ 自己的循环 |
| 想在 Claude 上快速得到可用的工具循环，并能在每一轮插入钩子 | Anthropic tool runner |
| 开箱就需要多 Agent 委派、护栏、会话和追踪 | OpenAI Agents SDK |
| 在 Google Cloud 上，或需要 Gemini 模型 | `google-genai`（企业场景用 Vertex AI 后端） |
| 必须同时支持多家厂商 | 自己定义一个薄的 provider 接口，每个 SDK 写一个适配器 |

本 wiki 项目的推荐默认做法：先亲手写一遍循环，等你能说清楚自己需要某个辅助库或框架的哪一项具体功能时，再引入它。

## 代码示例

三家用不同方式表达同一个工具——但*概念*（名字、描述、带类型的参数）完全相同：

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

这也是 [`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) 项目中 `LLMProvider` 接口如此精简的原因：换厂商只需换适配器，不用改循环。

## 常见误区

::: warning "Anthropic 的 tool runner 就是 Claude Agent SDK"
它们是不同的包。tool runner 属于常规的 `anthropic` SDK，循环的是*你*定义的工具；Claude Agent SDK 则是做成库的 Claude Code Harness，自带内置工具。
:::

::: warning "用了 Agent 框架，就不需要理解循环"
框架会把循环藏起来，直到出问题——步数上限、格式错误的结果、上下文溢出。要调试，就必须知道底下发生了什么。
:::

::: warning "自动函数调用是免费的"
每一次自动往返都是一次新的模型调用，输入是完整的历史。要设上限，并记录它做了什么。
:::

::: warning "选了 SDK 就锁定了模型"
大多不会：Agents SDK 能通过适配器接其他厂商，而在你自己的代码里放一个薄的 provider 接口，切换成本就很低。更难摆脱的锁定，其实是针对某个模型调好的提示词和工具描述。
:::

## 讨论问题

- 做一个会把问题升级给专家的客服机器人，你会从交接开始，还是从自己写的路由开始？为什么？
- 追踪默认开启并把数据发到厂商的面板，你失去了什么，又得到了什么？
- 你的团队同时用两家模型厂商。厂商边界应该放在代码的哪一层？

## 参考资料

- Anthropic, [Tool runner (SDK)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)
- Anthropic, [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- OpenAI, [Agents SDK documentation](https://openai.github.io/openai-agents-python/)——参见 [Tools](https://openai.github.io/openai-agents-python/tools/)、[Handoffs](https://openai.github.io/openai-agents-python/handoffs/)、[Tracing](https://openai.github.io/openai-agents-python/tracing/)、[Models](https://openai.github.io/openai-agents-python/models/)
- Google, [Google Gen AI Python SDK](https://googleapis.github.io/python-genai/)
- Google Cloud, [Function calling (Vertex AI)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)
