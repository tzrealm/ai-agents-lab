# Fault Tolerance

> **TL;DR**: In production, model APIs return 429s and 5xx errors, tools time out, and long tasks get interrupted. Put a timeout on everything, retry only what is safe to retry (with exponential backoff, jitter, and a cap), make action tools idempotent with idempotency keys, degrade gracefully with fallbacks and circuit breakers, checkpoint long tasks so they resume instead of restart — and when a tool fails, tell the model what went wrong and what to do next.

## Background and motivation

An agent is a distributed system with an unreliable component in the middle. Each task makes many calls — to a model API, to your tools, to third-party services — and each call can fail. With 20 calls per task and a 1% failure rate per call, about 18% of tasks hit at least one failure ($1 - 0.99^{20}$). Without handling, every one of those becomes a failed task (see [Why Agent Demos Break in Production](./why-demos-break)).

Agents add two twists to classic fault tolerance. First, the model itself can *handle* some errors if you report them well: a clear error message turns a crash into a corrected retry. Second, agents take actions with side effects, so a naive retry can send the email twice.

## Core concepts

### Classify the failure first

| Failure | Examples | Retry? | Who handles it |
|---|---|---|---|
| **Transient infrastructure** | Connection reset, timeout, 5xx, provider overloaded | Yes, with backoff | Harness |
| **Rate limit** | HTTP 429 | Yes, after the server's `retry-after` if present | Harness |
| **Quota / billing** | Spend limit reached | No — retries keep failing | Harness → alert a human |
| **Bad request** | 400, invalid schema, unknown tool | No (same request fails again) | Fix the code |
| **Tool logic error** | "Product not found", invalid argument value | Not blindly — let the model decide | Model, via an error result |
| **Model-level** | `max_tokens` cut-off, refusal, step-limit hit | Depends | Harness policy |

On the Anthropic API, for example, `429 rate_limit_error`, `500 api_error`, `504 timeout_error`, and `529 overloaded_error` are distinct types, and a 429 may carry a `retry-after` header. A 429 caused by reaching a monthly spend cap has no `retry-after` and won't succeed on retry ([Errors](https://platform.claude.com/docs/en/api/errors), [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)).

### Timeouts everywhere

Every external call needs a deadline: model calls, tool calls, the whole task. Without one, a hung connection holds a worker forever. Set:

- **Per-call timeouts** sized to the call (a lookup: seconds; a long generation: minutes, and prefer streaming).
- **A task-level budget** for wall time, steps, and cost, so one runaway task can't consume everything.

Official SDKs usually have defaults — the Anthropic Python SDK times out after 10 minutes and retries some errors twice by default ([Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)) — but know what they are and override them deliberately.

### Retries with exponential backoff and jitter

Retrying immediately into an overloaded service makes the overload worse. The standard recipe, described in the AWS Builders' Library article [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter):

$$
\text{delay}_n = \text{random}\left(0,\ \min(\text{cap},\ \text{base} \cdot 2^{n})\right)
$$

- **Exponential** growth backs off quickly.
- **Jitter** (the randomness) spreads out clients that failed at the same moment, so they don't retry in lockstep.
- **A cap and a max attempt count** bound the total wait.
- **Honor `retry-after`** when the server sends it.
- **Retry at one layer only.** The AWS article's example: five layers that each retry three times can multiply load on the bottom service by $3^5 = 243$.

### Idempotent tools and idempotency keys

A retry is safe only if doing the operation twice has the same effect as doing it once.

- **Read tools** (search, get) are naturally idempotent.
- **Action tools** (create order, send email, charge card) are not. Make them idempotent with an **idempotency key**: the caller generates a unique key per logical operation; the server stores the first result for that key and returns it for repeats. Stripe's API, for example, accepts an `Idempotency-Key` header, returns the saved response for retries with the same key, and rejects a reused key with different parameters ([Stripe docs](https://docs.stripe.com/api/idempotent_requests)).
- **Derive the key from the task**, e.g. `hash(task_id, step, tool, args)`, not from a fresh random value per attempt — otherwise every retry looks new.
- If a downstream API doesn't support keys, keep your own ledger of completed actions and check it before acting.

### Fallbacks and graceful degradation

| Strategy | Example |
|---|---|
| **Model fallback** | Primary model overloaded → retry on another model or region; validate that your eval still passes on the fallback |
| **Tool fallback** | Live search fails → cached results, marked as possibly stale |
| **Reduced capability** | Answer without the failed tool and say what's missing |
| **Hand off** | Escalate to a human or a queue instead of guessing |

Degrade **visibly**: the user (and your traces) should know the answer came from a fallback path.

### Circuit breakers

If a dependency is clearly down, stop calling it for a while. Martin Fowler's [Circuit Breaker](https://martinfowler.com/bliki/CircuitBreaker.html) has three states:

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failures hit threshold
    Open --> HalfOpen: reset timeout
    HalfOpen --> Closed: trial succeeds
    HalfOpen --> Open: trial fails
```

While open, calls fail fast — and for an agent, the tool can return "search is temporarily unavailable" so the model can choose another path instead of waiting on timeouts. The AWS article notes a trade-off: breakers add modal behavior that can be hard to test, and a local retry budget (a token bucket for retries) is an alternative.

### Checkpointing long tasks

A 40-step task that crashes at step 35 shouldn't restart from step 1. Persist state after each step — messages, tool results, and which actions were completed — so a worker can resume. Combined with idempotency keys, resuming never repeats a side effect. Durable-execution engines automate this pattern; see [Async and Event-Driven Agent Architecture](./async-architecture) and [Session Logs, Resume, and Interrupts](./sessions-interrupts).

### Actionable error messages for the model

When a tool fails for a reason the model can fix, return the error *as a tool result* (`is_error: true`) instead of raising. Make it actionable:

| Unhelpful | Actionable |
|---|---|
| `Error` | `Product 'purple widget' not found. Known products: blue widget, gizmo, red widget.` |
| `KeyError: 'date'` | `Missing required argument 'date' (format YYYY-MM-DD).` |
| `429` | `Search is rate-limited. Retry in 30 s or answer without search.` |

Don't feed infrastructure noise (stack traces, internal hostnames) to the model; log it, and give the model the part it can act on. See [Writing Tools the Model Can Use Well](./tool-design).

## Code example

A retry helper with full jitter, `retry-after`, and a list of retryable errors:

```python
import random, time

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}

def call_with_retries(fn, *, max_attempts=5, base=0.5, cap=30.0, sleep=time.sleep):
    for attempt in range(max_attempts):
        try:
            return fn()
        except ApiError as exc:                     # your client's error type
            last = attempt == max_attempts - 1
            if exc.status not in RETRYABLE_STATUS or exc.is_quota_exhausted or last:
                raise
            delay = exc.retry_after or random.uniform(0, min(cap, base * 2 ** attempt))
            sleep(delay)
```

And an idempotent action tool:

```python
def create_order(args, ctx):
    key = f"{ctx.task_id}:{ctx.step}:create_order"
    if (done := ctx.ledger.get(key)) is not None:
        return done                                  # repeat: return the first result
    order = orders_api.create(**args, idempotency_key=key)
    ctx.ledger.put(key, order.id)
    return order.id
```

In the eval project [`08-agent-evals`](/projects/08-agent-evals) the runner treats infrastructure exceptions as failed trials rather than crashing, and the calculator returns an actionable `is_error` result for division by zero; there's an eval case that checks the agent handles it.

## Common misconceptions

::: warning "Just retry everything"
Retrying a 400 fails the same way; retrying a non-idempotent action can duplicate it; retrying at every layer multiplies load. Classify first.
:::

::: warning "The SDK handles retries, so I'm done"
SDK retries cover transient API errors. They don't make your tools idempotent, checkpoint long tasks, or tell the model what went wrong.
:::

::: warning "Tool errors should raise exceptions"
Exceptions crash the loop. Errors the model can act on should come back as tool results so it can correct course.
:::

::: warning "A fallback model is a drop-in replacement"
Different models behave differently with the same prompts and tools. Run your eval on the fallback before you rely on it.
:::

## Discussion questions

- Which of your agent's tools have side effects? What would happen if each were called twice?
- Where in your stack do retries happen today? Could they multiply?
- What state would you need to persist to resume a task at step 35 of 40?
- When should an agent stop retrying and hand off to a human?

## References

- AWS Builders' Library (Marc Brooker), [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- Martin Fowler, [CircuitBreaker](https://martinfowler.com/bliki/CircuitBreaker.html), 2014
- Stripe, [Idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- Anthropic, [API errors](https://platform.claude.com/docs/en/api/errors) and [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- Anthropic, [Python SDK — retries and timeouts](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
