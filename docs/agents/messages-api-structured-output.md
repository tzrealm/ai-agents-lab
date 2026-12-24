# Messages APIs and Structured Output

> **TL;DR**: Every chat-style LLM API is a **stateless function** from a list of role-tagged messages (plus a system prompt and tool definitions) to one new assistant message and a **stop reason**. You own the conversation history and must resend it every call. When code — not a human — reads the answer, ask for **structured output** constrained by a JSON schema instead of parsing free text.

## Background and motivation

Agents are built out of API calls. Before writing a loop, you need a precise picture of what one call takes and returns: what the model actually "sees", why it forgets things between calls, what the token limits mean, and how to tell a finished answer from one that was cut off. Most "the agent did something weird" bugs trace back to one of these basics — history that wasn't resent, a `max_tokens` cut-off treated as a final answer, or a regex that broke on slightly different JSON.

This article uses the Anthropic Messages API for concrete examples; OpenAI and Google APIs follow the same shape with different field names (see [SDKs compared](./sdk-comparison)).

## Core concepts

### The request: roles, system prompt, content blocks

A request to `POST /v1/messages` carries:

| Field | What it is |
|---|---|
| `model` | Which model to run, e.g. `claude-opus-5-5` |
| `system` | Top-level instructions for the whole conversation: role, rules, output style |
| `messages` | Alternating `user` / `assistant` turns; the first must be `user` |
| `max_tokens` | Hard cap on **output** tokens for this response |
| `tools` | Optional tool definitions (see [Tool calling](./tool-calling)) |

Each message's `content` is either a string or a list of **content blocks** — `text`, `image`, `document`, and, once tools are involved, `tool_use` and `tool_result`. Thinking models may also return `thinking` blocks. Treat the content as a list of typed blocks from day one; code that assumes `content[0].text` breaks as soon as a tool call or thinking block appears first.

### Stateless: you are the memory

The API keeps no conversation state between calls. "Multi-turn" means *you* append the assistant's reply and the next user message, then send the whole list again:

```mermaid
sequenceDiagram
    participant App
    participant API as Messages API
    App->>API: system + [user1]
    API-->>App: assistant1
    Note over App: append assistant1, user2
    App->>API: system + [user1, assistant1, user2]
    API-->>App: assistant2
```

Consequences worth internalizing:

- Every call pays for the **entire** history again in input tokens (prompt caching softens the cost but not the size).
- "Memory" across sessions is something you build — see [Context, state, and memory](./context-state-memory).
- You can edit history before resending (trim, summarize, inject), which is the basis of [context engineering](./context-engineering) and [compaction](./context-compaction). Some providers now also offer server-side conversation state as an option, but the client-side model above is the one to understand first.

### Other providers use other endpoints

`POST /v1/messages` is Anthropic's endpoint, not a universal standard. As of December 2026:

| Provider | Endpoint | Notes |
|---|---|---|
| Anthropic | `POST /v1/messages` | Related: `/v1/messages/count_tokens`, `/v1/messages/batches` |
| OpenAI | `POST /v1/responses` | [Recommended for new projects](https://developers.openai.com/api/docs/guides/migrate-to-responses) |
| OpenAI | `POST /v1/chat/completions` | Older, still supported and widely imitated |
| Google Gemini | `POST /v1beta/interactions` | [Recommended for new projects](https://ai.google.dev/gemini-api/docs/interactions-overview) |
| Google Gemini | `POST /v1beta/models/{model}:generateContent` | The original API, still supported |

Two things to know:

- **Many services speak someone else's format.** DeepSeek offers both an OpenAI-format and an [Anthropic-format](https://api-docs.deepseek.com/guides/anthropic_api/) API, and so do local servers such as [vLLM](https://docs.vllm.ai/en/latest/serving/online_serving/) and [Ollama](https://docs.ollama.com/api/anthropic-compatibility). Switching often means changing only the base URL, API key, and model name, but "compatible" rarely means complete: check which fields are ignored or unsupported.
- **Some APIs can store the conversation for you.** With Responses you can pass `previous_response_id`, and with Interactions `previous_interaction_id`, instead of resending the history.

The core idea carries over: send messages, tool definitions, and settings; get back text or tool-call requests; run the tools and return the results. Learn one API well and moving to another is mostly a matter of field names and message formats.

### Tokens and limits

Models read and write **tokens** (sub-word pieces), not characters. Two limits matter:

- **Context window**: the maximum of input + output tokens the model can handle in one call. Current Claude models list windows of up to 1M tokens; check the [models overview](https://platform.claude.com/docs/en/about-claude/models/overview) for exact numbers per model.
- **`max_tokens`**: your cap on this response's output. Hitting it stops generation mid-thought with `stop_reason: "max_tokens"`.

Every response returns a `usage` object (`input_tokens`, `output_tokens`, plus cache counters); log it from the start — it is your cost and latency signal. Use the provider's token-counting endpoint rather than guessing with another vendor's tokenizer.

### Sampling parameters

Classic sampling knobs are `temperature` (randomness), `top_p` (nucleus sampling) and `top_k`. They are still common across providers, but **newer Claude models reject them**: on Claude Opus 4.7 and later models, sending them returns a 400 error, and Anthropic's API version `2026-10-21` rejects them on every model. On those models you steer behaviour with the prompt and with the `effort` setting (`output_config.effort`) instead. Practical rule: don't build your agent's correctness on a low temperature; build it on clear instructions, schemas, and validation.

### Stop reasons

The `stop_reason` field tells you *why* the model stopped. Your loop must branch on it — never assume "a response came back" means "the task is done".

| `stop_reason` | Meaning | What your code should do |
|---|---|---|
| `end_turn` | The model finished its turn naturally | Use the answer |
| `tool_use` | The model wants you to run one or more tools | Execute them, send results, call again |
| `max_tokens` | Output hit your `max_tokens` cap | Treat as truncated: raise the cap, continue, or report |
| `stop_sequence` | A custom stop sequence was generated | Handle per your protocol |
| `pause_turn` | A long server-side tool turn paused | Send the content back to let it continue |
| `refusal` | The model declined for safety reasons | Don't parse content as an answer; inspect `stop_details`, show a fallback |

OpenAI and Gemini use different names (e.g. `finish_reason`), but the categories are the same.

### Structured output

When a program consumes the answer, free text is a liability. **Structured output** constrains generation so the response is guaranteed to be valid JSON matching a schema you provide.

On the Anthropic API there are two complementary features ([docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)):

| Feature | Where | Guarantees |
|---|---|---|
| JSON outputs | `output_config: {"format": {"type": "json_schema", "schema": {...}}}` | The response text is JSON that validates against the schema |
| Strict tool use | `"strict": true` on a tool definition | Tool-call inputs validate against the tool's `input_schema` |

The Python SDK wraps JSON outputs with `client.messages.parse()`: pass a Pydantic model as `output_format`, and the SDK converts it to a schema, sends it as `output_config.format`, validates the reply, and returns the typed object in `response.parsed_output`.

Schemas have limits: per the docs, recursive schemas, `oneOf` (use `anyOf`) and `not` are not supported, objects need `additionalProperties: false`, and numeric/length constraints like `minimum` or `maxLength` are not enforced by the API — the SDK helpers move them into the field description and check them client-side instead.

Other providers expose the same idea under different names — for example an OpenAI-style `response_format` with a JSON schema. The concept transfers; the exact supported schema subset differs per provider, so check each one's docs.

## Code example

A typed extraction with the Anthropic Python SDK (illustrative; see the [project](/projects/02-tool-calling-loop) for a full, tested loop):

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

Note the `stop_reason` check: a truncated or refused response is not a valid answer, schema or not.

## Common misconceptions

::: warning "The model remembers our previous conversation"
The API is stateless. If it "remembers", it's because your app resent the history (or a product feature did it for you). Drop a message from the list and the model has never seen it.
:::

::: warning "Ask for JSON in the prompt and parse it with a regex"
Prompt-only JSON works most of the time, which is exactly the problem — it fails rarely and unpredictably (a trailing comment, a markdown fence, a missing field). Use schema-constrained output and still validate.
:::

::: warning "temperature=0 makes the agent deterministic"
Even where it's supported, low temperature doesn't guarantee identical outputs across calls, and newer Claude models don't accept it at all. Determinism for *tests* comes from a fake LLM, not from sampling settings.
:::

::: warning "A response with text in it is a finished answer"
Check `stop_reason`. A `max_tokens` response can look plausible and be cut off mid-sentence; a `tool_use` response is a request, not an answer.
:::

::: warning "Prefill the assistant turn to force a format"
Older Claude models let you start the assistant message yourself (e.g. with `{`). Newer models return an error for assistant prefill; use structured output or system-prompt instructions instead.
:::

## Discussion questions

- Your agent's history is 200K tokens and growing. What are three different ways to keep each call affordable, and what does each lose?
- When would you choose JSON outputs over a "fake tool" whose input schema is the shape you want, or vice versa?
- Which stop reasons should a production agent retry automatically, and which should surface to a human?

## References

- Anthropic, [Messages API — Create a Message](https://platform.claude.com/docs/en/api/messages/create)
- Anthropic, [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- Anthropic, [Handling stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)
- Anthropic, [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- Anthropic, [Token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting)
