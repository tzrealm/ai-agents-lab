# Writing Tools the Model Can Use Well

> **TL;DR**: A tool definition is a **prompt**, and the model is its only reader. Good tools have unambiguous names, descriptions that read like docs for a new teammate, tight schemas (enums, required fields), outputs that spend tokens only on what the next step needs, and error messages that tell the model how to fix the call. Design a few tools around tasks, not one tool per API endpoint.

## Background and motivation

When an agent picks the wrong tool, passes a malformed argument, or drowns in a 40 KB response, the instinct is to blame the model. Usually the tool is the problem. The model can't read your code, ask you a question, or look at the API docs — it decides from the `name`, `description`, and `input_schema` alone, then reasons over whatever text you send back.

Anthropic's documentation calls detailed descriptions "by far the most important factor in tool performance" ([define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)), and its engineering post on [writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents) reports that small refinements to tool descriptions produced large gains in evaluation results. Treat tool definitions as code-adjacent prompts: review them, test them, and iterate on them.

## Core concepts

### Where a tool can go wrong

```mermaid
flowchart LR
    S[Select tool] --> F[Fill arguments]
    F --> R[Read output]
    R --> N[Next step]
    S -.-> E1[Name and<br/>description]
    F -.-> E2[Schema and<br/>examples]
    R -.-> E3[Output size<br/>and errors]
```

Each stage has its own lever. The table below maps symptoms to fixes.

| Symptom in transcripts | Likely cause | Fix |
|---|---|---|
| Calls the wrong tool, or none | Overlapping or vague names/descriptions | Rename, add "use when / don't use when" |
| Invents argument formats | Untyped strings, no examples | Enums, `format`, descriptions with examples, `input_examples` |
| Loops calling the same tool | Errors say "failed" without a hint | Actionable error messages |
| Context fills up fast | Tool dumps whole records | Filter, paginate, truncate, `response_format` |
| Many calls for one task | One tool per endpoint | Consolidate into task-level tools |

### Names: unambiguous and namespaced

- Use verbs and nouns the model would naturally reach for: `search_orders`, not `query_v2`.
- When tools span services, namespace them by prefix: `github_list_prs`, `slack_send_message`. This matters more as the tool list grows and when tools are loaded on demand. The engineering post notes that prefix vs. suffix naming can affect results differently per model — test it.
- Parameter names count too: `user_id` beats `user`; `start_date` beats `from`.

### Descriptions are documentation

Write each description as you would brief a new hire. Anthropic suggests at least 3–4 sentences per tool, covering:

1. What it does and what it returns.
2. When to use it — and when **not** to.
3. What each parameter means and how it changes behaviour.
4. Caveats and limits (coverage, units, rate limits, what it does *not* return).

### Schemas: let the type system talk

- Mark truly required fields `required`; give optional ones sensible defaults described in text.
- Use `enum` for closed sets (`"unit": {"enum": ["celsius", "fahrenheit"]}`) instead of hoping the model guesses the spelling.
- State formats explicitly (`"format": "date"`, "ISO 8601", "amount in cents").
- For complex or nested inputs, add `input_examples` — schema-valid sample inputs. Each example costs input tokens, so keep them for tools that need them.
- Turn on `strict: true` when malformed input would be costly (see [Tool calling](./tool-calling)).

### Outputs: high signal, few tokens

Tool output lands in the context window and stays there for every later call. Return what the next step needs:

- Prefer meaningful fields (`name`, `status`, `url`) over opaque internals (`uuid`, `mime_type`), unless a later call needs the id.
- Paginate, filter, and truncate with sensible defaults — and when you truncate, say so and suggest a narrower query. The engineering post mentions Claude Code caps tool responses at 25,000 tokens by default.
- Consider a `response_format` parameter (e.g. `"concise"` vs `"detailed"`) so the model can ask for ids only when it needs them. In the post's Slack example, the concise form used about a third of the tokens of the detailed one.

### Errors: tell the model how to recover

Return failures as `is_error` results whose message names the problem and the fix:

| Bad | Good |
|---|---|
| `Error 400` | `Invalid date '2024-13-01': month must be 01–12. Use YYYY-MM-DD.` |
| `Not found` | `No customer with email 'ann@exmaple.com'. Did you mean 'ann@example.com'? Search by name with search_customers.` |
| `Traceback (most recent call last): ...` | `The weather service timed out. Retry once; if it fails again, tell the user the data is unavailable.` |

### Consolidate around tasks

Wrapping every API endpoint as a tool pushes orchestration onto the model and multiplies calls. Prefer fewer, task-shaped tools:

| Endpoint-shaped | Task-shaped |
|---|---|
| `list_users`, `list_events`, `create_event` | `schedule_event` (finds availability, then books) |
| `read_logs` (everything) | `search_logs(query, since)` returning matching lines with context |
| `create_pr`, `review_pr`, `merge_pr` | one `pull_request` tool with an `action` enum |

But don't merge unrelated actions just to shrink the list — a tool whose description needs "and also..." five times is a sign to split. And if two tools could plausibly answer the same request, the model will sometimes pick the wrong one: remove the overlap or explain in each description when to use the other.

## Code example

A bad → good rewrite of the same tool:

```python
# Bad: vague name, one-line description, untyped free-form parameter
bad_tool = {
    "name": "lookup",
    "description": "Looks up data.",
    "input_schema": {
        "type": "object",
        "properties": {"q": {"type": "string"}},
    },
}

# Good: clear name, docs-style description, typed and constrained inputs
good_tool = {
    "name": "orders_search",
    "description": (
        "Search a customer's orders by status and date range. Returns at most `limit` orders, "
        "newest first, each as 'order_id | date | status | total'. Use this to answer questions "
        "about order history or delivery status; do not use it for refunds (use orders_refund). "
        "Dates are inclusive and in the store's local time zone."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_email": {"type": "string", "description": "Exact email on the account."},
            "status": {"type": "string", "enum": ["pending", "shipped", "delivered", "cancelled"]},
            "since": {"type": "string", "format": "date", "description": "YYYY-MM-DD, inclusive."},
            "limit": {"type": "integer", "description": "1-50, default 10."},
        },
        "required": ["customer_email"],
        "additionalProperties": False,
    },
}
```

The project's tools in [`02-tool-calling-loop`](/projects/02-tool-calling-loop) follow the same pattern; for instance, its weather tool's error lists the cities it does know.

## Common misconceptions

::: warning "The description is for humans; the model reads the code"
The model only sees `name`, `description`, and `input_schema`. If a constraint isn't there, it doesn't exist for the model.
:::

::: warning "More tools means a more capable agent"
Every tool costs context and adds a choice the model can get wrong. A few well-designed, task-level tools usually beat dozens of thin wrappers.
:::

::: warning "Return everything; the model will find what it needs"
Large outputs crowd out the instructions and earlier results, raise cost on every later call, and make mistakes more likely. Filter at the source.
:::

::: warning "Tool design is done once it works in a demo"
Tool quality shows up across many varied tasks. Read transcripts, measure with evals (see [Evaluating agents](./evaluating-agents)), and refine — the model itself is a good reviewer of its own tool descriptions.
:::

## Discussion questions

- Pick an internal API you know well. Which three task-level tools would you expose instead of its endpoints?
- When is it better to return an opaque id the model must pass back, and when a human-readable name?
- How would you detect, from logs alone, that a tool description is confusing the model?

## References

- Anthropic, [Writing effective tools for agents — with agents](https://www.anthropic.com/engineering/writing-tools-for-agents), 2025
- Anthropic, [Define tools: best practices for tool definitions](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)
- Anthropic, [Handle tool calls: errors with is_error](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) (appendix on prompt-engineering tools)
