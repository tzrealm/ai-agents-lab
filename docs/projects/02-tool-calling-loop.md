# 02 · Tool-Calling Loop

> **What you'll build**: a complete tool-calling loop in plain Python — tool definitions, dispatch, parallel execution, `is_error` results, stop-reason handling, and a step limit — tested with a deterministic fake LLM, plus an optional real provider on the Anthropic API.

- **Read first**: [Tool Calling End to End](/agents/tool-calling), [Messages APIs and Structured Output](/agents/messages-api-structured-output), [Writing Tools the Model Can Use Well](/agents/tool-design)
- **Source**: `projects/02-tool-calling-loop/` in the repo
- **Stage**: [Stage 2 · LLM APIs & tool calling](/roadmap)

## Run it

```bash
cd projects/02-tool-calling-loop
uv sync
uv run python main.py     # scripted demo, no API key
uv run pytest             # no network, no key

# optional: real model
export ANTHROPIC_API_KEY=...          # never commit keys
uv run --extra anthropic python main.py --provider anthropic "What's 2 ** 16 km in miles?"
```

The default demo output:

```text
  step 1 | get_weather({"city": "Paris"}) -> [ok] Paris: 18.5 °C, light rain
  step 1 | get_weather({"city": "Tokyo"}) -> [ok] Tokyo: 24.0 °C, sunny
  step 2 | convert_units({"value": 18.5, "from_unit": "c", "to_unit": "f"}) -> [ok] 18.5 c = 65.3 f
  step 2 | calculator({"expression": "avg(18.5, 24)"}) -> [ERROR] Unsupported syntax (function calls). ...
  step 3 | calculator({"expression": "(18.5 + 24) / 2"}) -> [ok] 21.25

status: completed after 4 model call(s)
```

Two parallel calls in step 1, an error result in step 2, a corrected retry in step 3, and a final answer in step 4.

### Run it with a local model (Ollama)

No API key? [Ollama](https://ollama.com/) serves an [Anthropic-compatible endpoint](https://docs.ollama.com/api/anthropic-compatibility), and the Anthropic SDK reads its address from `ANTHROPIC_BASE_URL`, so the same code runs against a local model unchanged. With Ollama running:

```bash
ollama pull qwen3.5:9b                # about 7.6 GB; any model with tool support works

export ANTHROPIC_BASE_URL=http://localhost:11434
export ANTHROPIC_API_KEY=ollama       # any non-empty value
export AGENT_MODEL=qwen3.5:9b
uv run --extra anthropic python main.py --provider anthropic
```

In one run with Ollama 0.40.11, `qwen3.5:9b` finished the demo prompt in 3 model calls (output will vary between runs):

```text
  step 1 | get_weather({"city": "Paris"}) -> [ok] Paris: 18.5 °C, light rain
  step 1 | get_weather({"city": "Tokyo"}) -> [ok] Tokyo: 24.0 °C, sunny
  step 2 | convert_units({"value": 18.5, "from_unit": "c", "to_unit": "f"}) -> [ok] 18.5 c = 65.3 f
  step 2 | calculator({"expression": "(18.5 + 24.0) / 2"}) -> [ok] 21.25

status: completed after 3 model call(s)
```

- The first call is slow because the model has to load into memory.
- Ollama supports only a subset of the Anthropic API; for example, `tool_choice` and token counting are not available.
- To go back to Claude, run `unset ANTHROPIC_BASE_URL AGENT_MODEL` and set a real API key.

## Architecture

```mermaid
flowchart LR
    M["main.py"] --> A["agent.py<br/>run_agent"]
    A --> L["llm.py<br/>LLMProvider"]
    A --> R["tools.py<br/>ToolRegistry"]
    L --> F["ScriptedLLM"]
    L --> N["AnthropicLLM"]
    R --> T["calculator<br/>weather, units"]
```

| File | Responsibility |
|---|---|
| `llm.py` | Provider protocol; the scripted fake; the optional Anthropic adapter |
| `tools.py` | Tool definitions and implementations; registry that never raises |
| `agent.py` | The loop: call model → run tools → one result message → repeat |
| `main.py` | CLI and the scripted demo conversation |

## Walkthrough

### 1. A provider interface small enough to fake

The loop only needs `complete(system, messages, tools) -> LLMResponse`. `LLMResponse` keeps two views of the assistant turn: parsed `content` (text and `tool_use` blocks) for the loop's logic, and `raw_content` to append to history unchanged — so blocks the loop doesn't parse, like thinking blocks, survive the round trip.

<<< @/../projects/02-tool-calling-loop/llm.py#types

The fake replays a script. A step can be a fixed response or a function of the conversation so far, which lets the final answer depend on real tool results. Every request is recorded for assertions.

<<< @/../projects/02-tool-calling-loop/llm.py#fake

### 2. Tools: definitions the model reads, functions you run

Each `Tool` bundles the three fields sent to the model with the Python function behind it. Descriptions say what the tool returns and what it can't do; schemas use `enum` and `additionalProperties: false`.

<<< @/../projects/02-tool-calling-loop/tools.py#definitions

The registry is the safety net: unknown tools, missing or unexpected parameters, `ToolError`s with model-facing messages, and even unexpected exceptions all become `ToolResult(..., is_error=True)` instead of crashing the loop.

<<< @/../projects/02-tool-calling-loop/tools.py#registry

### 3. Executing a turn: parallel, ordered, one message

`pool.map` runs calls concurrently but returns results in call order; `zip(..., strict=True)` pairs each result with its `tool_use` id, and everything goes into **one** user message.

<<< @/../projects/02-tool-calling-loop/agent.py#execute

### 4. The loop and its exits

Each pass through the loop does the following:

1. **Call the model** with the system prompt, the full `messages` list, and the tool definitions.
2. **Save the reply**: append the model's reply to `messages` unchanged.
3. **Check the stop reason**: if it isn't `tool_use`, stop and return the matching status.
4. **Run the tools**: put all the results in one user message, append it to `messages`, and start the next pass.

The model remembers nothing on its own; `messages` is the only way it knows what has happened so far, so neither step 2 nor step 4 can be skipped.

The loop branches on `stop_reason`: `tool_use` continues; `end_turn` returns the answer; `max_tokens` and `refusal` are reported rather than raised; anything else stops with that reason; and `max_steps` bounds the whole thing.

<<< @/../projects/02-tool-calling-loop/agent.py#loop

### 5. The real provider

`AnthropicLLM` makes the same call with `client.messages.create(...)`, converts `text` and `tool_use` blocks, and passes `response.content` through as `raw_content`. It sends no sampling parameters, no thinking configuration, and no forced `tool_choice` — newer Claude models reject the first and last, and adaptive thinking is the default. The SDK is imported lazily so tests never need it.

<<< @/../projects/02-tool-calling-loop/llm.py#anthropic

### 6. The scripted demo

<<< @/../projects/02-tool-calling-loop/main.py#demo-script

## What the tests check

| Test | Property |
|---|---|
| `test_parallel_tool_calls_return_all_results_in_one_user_message_in_order` | One user message, ids `a, b, c` in call order |
| `test_parallel_execution_preserves_order_even_when_calls_finish_out_of_order` | A slow first call still comes first |
| `test_tool_error_is_sent_back_with_is_error_and_loop_continues` | Error results reach the model and the loop recovers |
| `test_unknown_tool_does_not_crash_the_loop` | Hallucinated tool names become error results |
| `test_step_limit_stops_a_model_that_never_finishes` | `max_steps` bounds model calls |
| `test_max_tokens_and_refusal_are_reported_not_raised` | Non-happy stop reasons are surfaced |
| `test_assistant_turn_is_appended_unchanged` | Raw content (e.g. thinking blocks) is preserved |
| `test_anthropic_provider_parses_blocks_and_keeps_raw_content` | Adapter parsing, with a stand-in client and no network |

## Exercises

1. Add a `strict: true` flag to each tool definition and decide which registry checks become redundant.
2. Add a per-tool retry budget: after two consecutive errors from the same tool, stop and report.
3. Add a `search_notes` tool that can return a lot of text, then add truncation with a "narrow your query" hint.
4. Write a `GeminiLLM` or `OpenAILLM` adapter for the same `LLMProvider` protocol (see [SDKs compared](/agents/sdk-comparison)).
5. Switch the Anthropic adapter to streaming and print text deltas as they arrive.

Next: [The agent loop and ReAct](/agents/agent-loop-react) and project [`03-react-agent`](/projects/03-react-agent).
