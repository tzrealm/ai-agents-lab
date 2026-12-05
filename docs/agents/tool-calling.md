# Tool Calling End to End

> **TL;DR**: The model never runs anything. It returns a structured **request** (`tool_use`: a name, an id, and JSON input); *your code* runs the tool and sends back a `tool_result` carrying the same id. Repeat while `stop_reason` is `"tool_use"`. Get the bookkeeping right — every call answered, ids matched, all parallel results in one message, failures reported as `is_error` — and you have the core of every agent.

## Background and motivation

An LLM on its own can only produce text. Tool calling (also called *function calling*) is the protocol that lets it act: look something up, compute, write a file, call an API. It's what turns the "think → act → observe" loop from [What is an agent](./what-is-an-agent) into real code.

The protocol is simple but strict. Most real-world breakage comes from the plumbing, not the model: a missing result for one of three parallel calls, results split across messages, an exception that kills the loop instead of being reported back, or a loop with no step limit. This article walks through one full round trip and the rules that keep it valid. The hands-on project, [`02-tool-calling-loop`](/projects/02-tool-calling-loop), implements every piece with tests.

## Core concepts

### One round trip

```mermaid
sequenceDiagram
    participant App as Your code
    participant LLM as Model API
    participant T as Tool
    App->>LLM: messages + tools
    LLM-->>App: tool_use (id, name, input)<br/>stop_reason = tool_use
    App->>T: run name(input)
    T-->>App: output or error
    App->>LLM: tool_result (same id)
    LLM-->>App: final text<br/>stop_reason = end_turn
```

### 1. Define the tool

A tool definition has three required parts ([Anthropic: define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)):

| Field | Purpose |
|---|---|
| `name` | Identifier the model uses to call it; must match `^[a-zA-Z0-9_-]{1,128}$` |
| `description` | Plain-text docs: what it does, when to use it, what it returns, its limits |
| `input_schema` | JSON Schema for the arguments |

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

The model only ever sees these three fields — never your implementation. How to write them well is the subject of [Writing tools the model can use well](./tool-design).

### 2. The model asks: `tool_use`

If the model decides a tool helps, the response has `stop_reason: "tool_use"` and one or more `tool_use` blocks, often after some text:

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

`tool_choice` controls whether a call happens: `auto` (default — the model decides), `none`, and on some models `any` / `tool` to force a call. Note that the newest Claude models (e.g. Claude Opus 5.5) reject forced `any`/`tool` with a 400; use `auto` plus a clear instruction, or structured output if you just need JSON.

### 3. You execute and reply: `tool_result`

Append the assistant message **unchanged**, run each tool, then send **one** user message containing one `tool_result` per `tool_use`:

```json
{
  "role": "user",
  "content": [
    {"type": "tool_result", "tool_use_id": "toolu_01A", "content": "Paris: 18.5 °C, light rain"},
    {"type": "tool_result", "tool_use_id": "toolu_01B", "content": "Tokyo: 24 °C, sunny"}
  ]
}
```

The rules ([Anthropic: handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)):

| Rule | Why |
|---|---|
| Every `tool_use` gets exactly one `tool_result` with the matching `tool_use_id` — even if it failed | Unanswered ids are an API error |
| Results come in the user message **immediately after** the assistant's tool-use message | Nothing may sit between a call and its answer |
| In that message, `tool_result` blocks come **first**; any text goes after them | Text before results is rejected |
| Send the same `tools` on the next request | The model may need to call again |
| Append the assistant content unchanged | It can contain blocks you don't parse, such as thinking blocks, that must be passed back |

### Parallel tool calls

A single response may contain several `tool_use` blocks — independent lookups the model wants at once. You may execute them concurrently, but **return all results together in a single user message**, with no text before them. Anthropic's troubleshooting guide notes that formatting results incorrectly — for example in separate user messages — "teaches" Claude to avoid parallel calls. If your tools can't run together, set `disable_parallel_tool_use: true` inside `tool_choice`. Order your results to match the calls; the ids do the real matching. Gemini states the same rule: return all function responses together in one turn ([Vertex AI function calling](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)).

### Errors are results, not exceptions

If a tool fails — bad input, unknown city, timeout — send a normal `tool_result` with `"is_error": true` and a message that says what went wrong *and what to try instead*. The model can then retry with corrected input or explain the failure to the user. Crashing the loop throws away everything the agent has done; silently dropping the result breaks the protocol. Because the model may retry, cap the number of steps.

### Strict schemas

Without constraints, the model *usually* produces valid input. Setting `"strict": true` on a tool (with `additionalProperties: false` and `required` in the schema) makes the API guarantee that `tool_use.input` validates against `input_schema` ([strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)). Keep your own validation anyway — it's cheap, and it covers semantic errors a schema can't (a city you have no data for).

### Streaming, at a high level

With streaming, the response arrives as server-sent events: `message_start`, then for each block `content_block_start` → many `content_block_delta` → `content_block_stop`, then `message_delta` (carrying `stop_reason` and usage) and `message_stop`. Text arrives as `text_delta`s; tool input arrives as `input_json_delta` fragments of partial JSON that you accumulate until the block stops. The SDKs have helpers that assemble the final message for you; only run a tool once its block is complete and the stop reason isn't `max_tokens`.

### The loop and its exits

| `stop_reason` | Loop action |
|---|---|
| `tool_use` | Execute, append results, call again |
| `end_turn` | Done — return the text |
| `max_tokens` | Truncated — don't run half-formed tool calls; report or retry with a higher cap |
| `refusal` | Stop and surface a fallback message |
| step limit reached | Stop — the model hasn't converged |

## Code example

The core loop from the project (full code embedded on the [project page](/projects/02-tool-calling-loop)), sketched against the Anthropic SDK:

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

If you'd rather not write this loop, the Anthropic SDK's tool runner does it for you — see [SDKs compared](./sdk-comparison). Writing it once by hand is still the best way to understand what the runner hides.

## Common misconceptions

::: warning "The model executes the tool"
For client tools, the model only emits a request. Your code decides whether, how, and with what permissions it runs — which is exactly where safety checks belong (see [Permissions and sandboxing](./permissions-sandboxing)).
:::

::: warning "Send each parallel result as soon as it's ready"
All results for one assistant turn go in **one** user message. Splitting them across messages makes the model less likely to call tools in parallel later in the conversation.
:::

::: warning "If a tool throws, let the exception propagate"
Report it as a `tool_result` with `is_error: true` and an actionable message. The model is often good at recovering — if you let it see the error.
:::

::: warning "Tool results are trusted data"
Tool output often contains text from web pages, emails, or files you don't control. It can carry prompt-injection attempts. Treat it as untrusted input (see [Security](./security)).
:::

## Discussion questions

- The model calls the same failing tool five times in a row. What should your loop do, and where would you put that logic?
- Which of your tools are safe to run in parallel, and which must run one at a time?
- When the response stops with `max_tokens` in the middle of a `tool_use` block, what exactly has the model asked for?

## References

- Anthropic, [Tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- Anthropic, [Define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)
- Anthropic, [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Anthropic, [Parallel tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)
- Anthropic, [Strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)
- Anthropic, [Streaming messages](https://platform.claude.com/docs/en/build-with-claude/streaming)
- Google Cloud, [Function calling (Vertex AI)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/multimodal/function-calling)
