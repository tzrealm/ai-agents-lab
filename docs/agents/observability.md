# Tracing, Cost, and Latency

> **TL;DR**: Record every agent run as a **trace**: a tree of **spans**, one per model call and tool call, with inputs, outputs, token usage, timing, and errors. Traces are how you debug, how you compute cost and latency per task, and where online evals and new eval cases come from. Follow the OpenTelemetry GenAI conventions where you can (they are still in development), and cut latency with prompt caching, smaller models for sub-steps, parallel tool calls, and streaming.

## Background and motivation

When an agent fails in production, the user's report is usually "it gave a wrong answer" or "it took forever". The cause is somewhere in a sequence of 5–50 steps: a tool returned an error the model misread, a retrieval step pulled the wrong document, the model looped on the same call. Without a step-by-step record you're guessing.

Agents also make cost and latency unpredictable. A chatbot has one model call per turn; an agent has as many as it decides to make, and every call re-sends a growing context. You can't control what you don't measure per step.

## Core concepts

### Traces and spans

A **trace** is one end-to-end run (one user task). A **span** is one timed operation inside it, with a parent, so spans form a tree:

```mermaid
flowchart TB
    A["invoke_agent<br/>6.2 s"] --> C1["chat model<br/>1.1 s"]
    A --> T1["execute_tool<br/>lookup 0.2 s"]
    A --> T2["execute_tool<br/>lookup 0.2 s"]
    A --> C2["chat model<br/>1.4 s"]
    A --> T3["execute_tool<br/>calculator"]
    A --> C3["chat model<br/>1.0 s"]
```

Reading a trace answers: which step failed, which step was slow, which step was expensive, and what exactly the model saw when it made a bad decision.

### What to log

| Level | Fields |
|---|---|
| **Trace (run)** | Trace id, user/session id (pseudonymous), agent version (prompt + tools + model), input, final output, status, total tokens, cost, wall time, steps |
| **Model-call span** | Model, request parameters, input messages (or a reference to them), output content, stop reason, input / output / cached tokens, latency, time to first token if streaming |
| **Tool-call span** | Tool name, call id, arguments, result (truncated), `is_error`, duration, retries |
| **Feedback / evals** | User rating, online judge scores, linked to the trace id |

Be deliberate about content: prompts and tool results may contain personal data or secrets. Redact, truncate, set retention limits, and restrict access to traces like you would to production databases.

### OpenTelemetry GenAI semantic conventions

[OpenTelemetry](https://opentelemetry.io/) (OTel) is the vendor-neutral standard for traces, metrics, and logs. Its **GenAI semantic conventions** define common names for LLM and agent telemetry, so different SDKs and backends can interoperate. As of this writing they live in a dedicated repository, [open-telemetry/semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai), and are marked **Development** — names can still change.

Examples from the current spec:

| Span | `gen_ai.operation.name` | Suggested span name | Some attributes |
|---|---|---|---|
| Model inference | `chat` (others exist) | `{operation} {gen_ai.request.model}` | `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons` |
| Tool execution | `execute_tool` | `execute_tool {gen_ai.tool.name}` | `gen_ai.tool.name`, `gen_ai.tool.call.id` |
| Agent invocation | `invoke_agent` | depends on available attributes | `gen_ai.agent.name` |

The spec also covers events, metrics (e.g. token usage, operation duration), MCP, and provider-specific conventions (Anthropic, OpenAI, AWS Bedrock, and others). Using these names now means less rework when the conventions stabilize and when you switch backends. The Anthropic Python SDK, for instance, emits a span per request when an OTel tracer provider is registered.

### The tooling landscape

You can export OTel data to any general-purpose backend, but LLM-specific tools add trace viewers built for conversations, plus datasets and evals on top of traces:

| Tool | What it is (briefly) |
|---|---|
| [LangSmith](https://docs.langchain.com/langsmith/home) | LangChain's platform for tracing, evaluation, and prompt engineering; works with many frameworks, not only LangChain; cloud, hybrid, or self-hosted |
| [Langfuse](https://github.com/langfuse/langfuse) | Open-source (MIT, except enterprise folders) LLM engineering platform: tracing, prompt management, evals, datasets; built on OpenTelemetry; self-hostable |
| [Arize Phoenix](https://github.com/Arize-ai/phoenix) | Open-source (Elastic License 2.0) observability and evaluation tool built on OpenTelemetry, with OpenInference auto-instrumentation |

Feature sets change quickly; check current docs before choosing. The important part is the data model — traces, spans, usage, feedback — which all of them share.

### Token and cost accounting

Cost per call is roughly:

$$
\text{cost} = \frac{t_\text{in} \cdot p_\text{in} + t_\text{cache-write} \cdot p_\text{cw} + t_\text{cache-read} \cdot p_\text{cr} + t_\text{out} \cdot p_\text{out}}{10^6}
$$

with prices $p$ in dollars per million tokens. Practical points:

- **Record usage from the API response**, not your own token estimate. On the Anthropic API, `usage.input_tokens` counts only tokens *after* the last cache breakpoint; total input is `cache_read_input_tokens + cache_creation_input_tokens + input_tokens`.
- **Aggregate per task, not per call.** The number that matters is cost per successful task, including retries and failed runs.
- **Agent costs grow superlinearly with steps**, because each call re-sends the conversation so far. Long tasks are where [context compaction](./context-compaction) and caching pay off.
- **Put prices in config**, with the date you looked them up. They change.

### Latency levers

| Lever | How it helps | Trade-off |
|---|---|---|
| **Prompt caching** | Reuse a stable prefix (tools → system → messages); cached reads are cheaper and faster. On the Anthropic API, cache reads are billed at a fraction of the base input price and don't count toward input-token rate limits | Prefix must be byte-stable; a change at one level invalidates everything after it; cache writes cost more |
| **Smaller models for sub-steps** | Routing, classification, summarizing tool output, simple extraction | Needs its own eval; quality may drop |
| **Parallel tool calls** | Independent lookups run concurrently instead of one per turn; also saves model round trips | Only for independent calls; side effects need care |
| **Streaming** | Users see progress and the first tokens early; total time is unchanged but perceived latency drops | More complex client and error handling |
| **Fewer steps** | Better tools (one call that returns what's needed), better prompts, plans | Requires error analysis to find wasted steps |
| **Output length limits** | Output tokens dominate generation time | Can truncate needed content |
| **Batch APIs** | For offline work (eval runs, backfills): Anthropic's Message Batches API is 50% cheaper; most batches finish within an hour | Not for interactive use |

Measure p50 and p95, not just the mean. Agents have long tails: one task that loops for 30 steps dominates both the bill and the user's memory.

## Code example

The project [`08-agent-evals`](/projects/08-agent-evals) has a deliberately tiny tracer (a context manager that writes JSONL) and wraps each step:

```python
with tracer.span("invoke_agent", **{"gen_ai.operation.name": "invoke_agent"}):
    for _ in range(max_steps):
        with tracer.span(f"chat {model}", **{"gen_ai.operation.name": "chat",
                                            "gen_ai.request.model": model}) as span:
            response = client.messages.create(...)
            span.set("gen_ai.usage.input_tokens", response.usage.input_tokens)
            span.set("gen_ai.usage.output_tokens", response.usage.output_tokens)
        ...
        for use in tool_uses:
            with tracer.span(f"execute_tool {use.name}",
                             **{"gen_ai.operation.name": "execute_tool",
                                "gen_ai.tool.name": use.name, "gen_ai.tool.call.id": use.id}):
                ...
```

Each line of `traces.jsonl` is one span:

```json
{"trace_id": "parallel-sum#0", "span_id": "s112", "parent_id": "s111",
 "name": "chat scripted-fake", "start": 61.9, "end": 63.6, "duration_s": 1.7, "status": "ok",
 "attributes": {"gen_ai.operation.name": "chat", "gen_ai.request.model": "scripted-fake",
                "gen_ai.usage.input_tokens": 373, "gen_ai.usage.output_tokens": 65,
                "gen_ai.response.finish_reasons": ["tool_use"]}}
```

The runner reads latency from each root span and sums usage from the `chat` spans into per-case cost, so failed runs are counted too. Swapping the tracer for the OTel SDK is a mechanical change because the names already match.

## Common misconceptions

::: warning "Logging the final answer is enough"
The final answer tells you *that* it failed, not *why*. You need each step's input, output, and timing to debug an agent.
:::

::: warning "Average latency is fine"
Agent latency is long-tailed. A good mean can hide a p95 that is ten times worse. Track percentiles and the step count behind them.
:::

::: warning "Cost per call is the metric"
What matters is cost per *successful task*, including retries, failed runs, and the growing context of later steps.
:::

::: warning "Tracing is only for production"
Your eval runs should produce the same traces. Error analysis on eval failures uses exactly the same tools as debugging production.
:::

## Discussion questions

- Which fields in your traces could contain personal data? How would you redact them without losing debuggability?
- If cost per task doubled overnight, which trace fields would you look at first?
- Which steps in an agent you know could move to a smaller model? How would you check quality didn't drop?
- When does streaming *not* help perceived latency?

## References

- OpenTelemetry, [GenAI semantic conventions repository](https://github.com/open-telemetry/semantic-conventions-genai) (status: Development)
- Anthropic, [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Anthropic, [Rate limits](https://platform.claude.com/docs/en/api/rate-limits) — cache-aware input-token limits
- Anthropic, [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [LangSmith docs](https://docs.langchain.com/langsmith/home) · [Langfuse](https://github.com/langfuse/langfuse) · [Arize Phoenix](https://github.com/Arize-ai/phoenix)
- Hamel Husain, [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), 2024 — on logging traces and looking at data
