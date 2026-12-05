# SDKs Compared: Anthropic, OpenAI Agents SDK, Google genai

> **TL;DR**: The three SDKs sit at different heights. The **Anthropic SDK** is a thin, typed client for the Messages API, with an optional **tool runner** that automates the tool loop. The **OpenAI Agents SDK** is an agent framework: `Agent`, `Runner`, tools, handoffs, guardrails, sessions, and tracing built in. The **Google Gen AI SDK** (`google-genai`) is a client for Gemini on both the Gemini Developer API and Vertex AI, with optional automatic function calling. Choose by how much of the loop you want to own.

## Background and motivation

After writing a [tool-calling loop](./tool-calling) by hand, the next question is what to reach for in real projects. Vendor SDKs differ less in *what* the model can do than in *how much structure they impose*: some hand you request/response objects, others hand you an agent runtime with opinions about multi-agent delegation, memory, and observability.

Picking the wrong height costs you either way — too low and you rebuild tracing and session storage; too high and you fight abstractions when you need control over every token in the context. This article compares the three main vendor SDKs on verified features only; framework-level options like LangGraph are covered in [Framework survey](./framework-survey).

## Core concepts

### Where each SDK sits

```mermaid
flowchart TB
    A["Raw HTTP API"] --> B["Client SDK<br/>(typed requests)"]
    B --> C["Loop helper<br/>(tool runner, AFC)"]
    C --> D["Agent framework<br/>(agents, handoffs)"]
    B -.- X["Anthropic SDK<br/>google-genai"]
    C -.- Y["Anthropic tool<br/>runner, genai AFC"]
    D -.- Z["OpenAI Agents SDK"]
```

### Anthropic SDK

The official client libraries (`anthropic` for Python; also TypeScript, Java, Go, Ruby, C#, PHP) wrap the [Messages API](./messages-api-structured-output):

- **`client.messages.create(...)`** — one request, typed response; you iterate `response.content` blocks and branch on `stop_reason`.
- **Streaming** — `client.messages.stream(...)` with helpers to collect the final message.
- **Structured output** — `client.messages.parse(..., output_format=PydanticModel)` returns `parsed_output`; `strict: true` on tools.
- **Tool runner (beta)** — decorate Python functions with `@beta_tool` (schema generated from the signature and docstring) and call `client.beta.messages.tool_runner(...)`; iterating the runner yields each message while the SDK executes tools and feeds results back until the model is done ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)).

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

There is **no agent abstraction** here: no handoffs, no built-in memory, no tracing UI. That's the point — it's the layer you build your own harness on. Anthropic's batteries-included option is a separate product, the **Claude Agent SDK**, which packages the Claude Code harness (built-in file/shell tools, permissions, subagents) as a library; see [Inside Claude Code](./inside-claude-code).

### OpenAI Agents SDK

A Python-first agent framework ([docs](https://openai.github.io/openai-agents-python/)) built around a small set of primitives:

| Primitive | What it does |
|---|---|
| `Agent` | An LLM with `instructions`, `tools`, optional `handoffs`, guardrails, output type |
| `Runner` | Runs the agent loop: `Runner.run(...)` (async) or `Runner.run_sync(...)` |
| Function tools | `@function_tool` turns a Python function into a tool; schema from the signature (via Pydantic) and docstring |
| Hosted tools | Tools run on OpenAI's side, e.g. `WebSearchTool`, `FileSearchTool`, `CodeInterpreterTool` |
| Agents as tools | `agent.as_tool()` lets one agent call another and get the result back |
| Handoffs | Delegate the conversation to another agent; shown to the model as a tool such as `transfer_to_refund_agent` |
| Guardrails | Validate inputs and outputs (input guardrails on the first agent, output guardrails on the last) |
| Sessions | A persistent memory layer for conversation history across runs |
| Tracing | **On by default**; records LLM generations, tool calls, handoffs, guardrails; disable with `OPENAI_AGENTS_DISABLE_TRACING=1` or per run |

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

It defaults to OpenAI's Responses API, also supports Chat Completions, and can use other providers through a custom `ModelProvider`, an OpenAI-compatible endpoint, or the LiteLLM / Any-LLM adapters (marked best-effort beta in the docs). Handoffs and guardrails are where it most differs from the other two — they're previews of [multi-agent patterns](./single-vs-multi-agent).

### Google Gen AI SDK (`google-genai`)

The unified Python SDK for Gemini ([docs](https://googleapis.github.io/python-genai/)):

- **One client, two backends** — `genai.Client(api_key=...)` for the Gemini Developer API, or a Google Cloud (Vertex AI) client with a project and location. The current SDK docs show `genai.Client(enterprise=True, project=..., location=...)` for this, while some examples and older code use `vertexai=True`.
- **`client.models.generate_content(model=..., contents=..., config=types.GenerateContentConfig(...))`** — the core call.
- **Function calling** — declare tools with `types.FunctionDeclaration` inside `types.Tool`, or simply pass Python functions in `config.tools`.
- **Automatic function calling (AFC)** — when you pass Python functions, the SDK calls them and sends results back for you, up to `maximum_remote_calls` (default 10); disable it with `types.AutomaticFunctionCallingConfig(disable=True)` and read `response.function_calls` yourself.
- **Modes** — `types.FunctionCallingConfig(mode=...)`: `AUTO` (default), `ANY` (must call), `NONE`, and `VALIDATED` (call or text, with schema enforced) per the [Vertex AI docs](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling).
- **Structured output** — `GenerateContentConfig(response_mime_type="application/json", response_schema=PydanticModel)` (or `response_json_schema` with a raw JSON schema); read `response.parsed`.
- **Returning results** — `types.Part.from_function_response(name=..., response={...})`; for parallel calls, return all responses together in one turn.

Like the Anthropic SDK, it's a client with a loop helper, not an agent framework.

### Side-by-side

| | Anthropic SDK | OpenAI Agents SDK | Google genai |
|---|---|---|---|
| Layer | API client + tool runner | Agent framework | API client + auto calling |
| Core call | `messages.create` | `Runner.run(agent, input)` | `models.generate_content` |
| Tool from a function | `@beta_tool` | `@function_tool` | pass the function in `tools` |
| Automatic loop | `tool_runner` (beta) | always (the `Runner`) | AFC, on by default for Python functions |
| Result matching | `tool_use_id` | handled by the SDK | function name / order (ids on newer models) |
| Structured output | `messages.parse`, `output_config.format` | agent `output_type` | `response_schema` / `response_json_schema` |
| Multi-agent | build it yourself | handoffs, agents as tools | build it yourself |
| Memory across runs | build it yourself | Sessions | build it yourself |
| Tracing | OpenTelemetry instrumentation; no built-in dashboard | built in, on by default | not built into the SDK (TODO: verify) |
| Model choice | Claude (also via cloud platforms) | OpenAI by default, others via adapters | Gemini |

### How to choose

| If you... | Start with |
|---|---|
| Want to learn the protocol, or need full control over context and every request | The plain client (Anthropic SDK or `google-genai`) and your own loop |
| Want a working tool loop fast, on Claude, with hooks into each turn | Anthropic tool runner |
| Need multi-agent delegation, guardrails, sessions, and tracing out of the box | OpenAI Agents SDK |
| Are on Google Cloud or need Gemini models | `google-genai` (Vertex AI backend for enterprise setups) |
| Must support several vendors | Your own thin provider interface, with one adapter per SDK |

A good default for this wiki's projects: write the loop yourself once, then adopt a helper or framework when you can name the specific feature you need from it.

## Code example

All three express the same tool in different ways — the *concept* (name, description, typed parameters) is identical:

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

This is why the project's `LLMProvider` interface in [`02-tool-calling-loop`](/projects/02-tool-calling-loop) is tiny: swapping vendors changes the adapter, not the loop.

## Common misconceptions

::: warning "The Anthropic tool runner is the Claude Agent SDK"
They are different packages. The tool runner lives in the regular `anthropic` SDK and loops over tools *you* define. The Claude Agent SDK is the Claude Code harness as a library, with built-in tools.
:::

::: warning "Using an agent framework means I don't need to understand the loop"
Frameworks hide the loop until something goes wrong — a step limit, a malformed result, a context overflow. Debugging requires knowing what's underneath.
:::

::: warning "Automatic function calling is free"
Each automatic round trip is another model call, with the full history as input. Cap it, and log what it does.
:::

::: warning "SDK choice locks in the model"
Mostly not: the Agents SDK supports other providers via adapters, and a thin provider interface in your own code makes switching cheap. The harder lock-in is prompts and tool descriptions tuned to one model's behaviour.
:::

## Discussion questions

- For a support bot that escalates to specialists, would you start with handoffs or with your own router? Why?
- What do you lose when tracing is on by default and sends data to a vendor dashboard — and what do you gain?
- Your team uses two model vendors. Where in your code should the vendor boundary sit?

## References

- Anthropic, [Tool runner (SDK)](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner)
- Anthropic, [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- OpenAI, [Agents SDK documentation](https://openai.github.io/openai-agents-python/) — see [Tools](https://openai.github.io/openai-agents-python/tools/), [Handoffs](https://openai.github.io/openai-agents-python/handoffs/), [Tracing](https://openai.github.io/openai-agents-python/tracing/), [Models](https://openai.github.io/openai-agents-python/models/)
- Google, [Google Gen AI Python SDK](https://googleapis.github.io/python-genai/)
- Google Cloud, [Function calling (Vertex AI)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)
