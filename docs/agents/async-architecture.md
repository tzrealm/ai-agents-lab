# Async and Event-Driven Agent Architecture

> **TL;DR**: Agent tasks take seconds to hours, so don't run them inside a web request. Accept the task, put it on a queue, let workers run the agent loop, persist state after every step, and stream progress back over SSE or WebSockets. Use durable execution (e.g. Temporal) or explicit checkpoints so tasks survive crashes and deploys, trigger agents from webhooks and events, and cap concurrency to fit your model provider's rate limits.

## Background and motivation

A development harness runs one agent in one process with one user watching a terminal. If it crashes, you restart it. Production is different:

- Tasks run longer than an HTTP timeout, a load balancer's idle limit, or a user's patience.
- Many tasks run at once, sharing rate limits and budgets.
- Processes restart for deploys, autoscaling, or crashes — mid-task.
- Work is often triggered by events (a new ticket, a failed build, a scheduled job), not by a person typing.

The agent loop itself barely changes. What changes is everything around it: where the loop runs, where its state lives, and how results get back to whoever is waiting.

## Core concepts

### From request/response to jobs

```mermaid
flowchart LR
    C[Client] -->|"POST /tasks"| A[API]
    A -->|enqueue| Q[(Queue)]
    A -->|"202 + task id"| C
    Q --> W1[Worker]
    Q --> W2[Worker]
    W1 <--> S[(State store)]
    W1 --> L["Model API<br/>and tools"]
    W1 -->|events| B[Event stream]
    B -->|"SSE or WS"| C
```

1. The API validates the request, creates a task record, enqueues a job, and returns `202 Accepted` with a task id immediately.
2. A **worker** picks up the job and runs the agent loop.
3. After each step, the worker writes state to a **state store** and publishes a progress event.
4. The client follows progress through a stream, polls `GET /tasks/{id}`, or receives a webhook when the task finishes.

### Job queues and workers

| Concern | What to do |
|---|---|
| **Delivery semantics** | Most queues are at-least-once: a job can be delivered twice (e.g. a worker dies before acking). Make processing idempotent — see [Fault Tolerance](./fault-tolerance) |
| **Visibility timeout / lease** | Long agent jobs must extend their lease (heartbeat), or the queue hands them to another worker while the first is still running |
| **Retries and dead letters** | Retry failed jobs a bounded number of times, then move them to a dead-letter queue for inspection |
| **Priorities** | Interactive tasks ahead of batch tasks; separate queues are simplest |
| **Cancellation** | Store a cancel flag the loop checks between steps; see [Session Logs, Resume, and Interrupts](./sessions-interrupts) |

### State persistence and checkpoints

Treat the agent's state as data, not as variables in a process:

- **What to store**: the message history (or a compacted form), tool results, completed side effects with their idempotency keys, step count, budget used, status.
- **When**: after every step, before acknowledging that step as done.
- **Resume**: a new worker loads the latest checkpoint and continues the loop. Because completed actions are recorded, they aren't repeated.

Frameworks increasingly provide this — for instance, graph-based frameworks often ship checkpointers (see [LangGraph in Depth](./langgraph)).

### Durable execution

Durable execution engines make "survive crashes and resume" the default. [Temporal](https://docs.temporal.io/workflows) is a well-known example:

- A **Workflow** is ordinary code whose progress is recorded in an **Event History**. After a crash, Temporal re-runs the workflow code and replays the history to restore its state.
- Because of replay, workflow code must be **deterministic** — no direct clock reads, random numbers, or network calls; the SDKs provide replay-safe alternatives.
- **Activities** do the side effects — API calls, database writes, **LLM calls**. An activity's result is saved in the history, so on replay it is reused rather than executed again.

For an agent, the loop becomes the workflow, and each model call and tool call becomes an activity with its own timeout and retry policy. You get checkpointing, retries, timers ("wait for approval up to 3 days"), and visibility without writing them yourself. The cost: another system to operate, and the discipline of keeping workflow code deterministic. Other workflow engines and cloud step-function services offer similar trade-offs.

### Webhooks and events

Event-driven agents start from things happening elsewhere:

| Trigger | Example |
|---|---|
| **Inbound webhook** | A new issue is opened → triage agent labels it |
| **Message or stream event** | A failed CI run → agent drafts a fix |
| **Schedule** | Nightly → agent summarizes yesterday's alerts |
| **Human response** | Approval granted → paused workflow resumes ([Human-in-the-Loop](./human-in-the-loop)) |

Webhook handlers should verify signatures, return quickly (enqueue, don't process inline), and deduplicate by event id — senders retry, so the same event can arrive more than once. Remember that event payloads are untrusted input (see [Security](./security)).

### Streaming progress to users

| Mechanism | Good for | Notes |
|---|---|---|
| **Polling** `GET /tasks/{id}` | Simple clients, long tasks | Easy; adds latency and load |
| **Server-Sent Events (SSE)** | One-way progress and token streams | Plain HTTP; the Anthropic API itself streams with SSE |
| **WebSockets** | Two-way: progress plus interrupts or approvals | More moving parts |
| **Webhook / notification** | "Done" callbacks for very long tasks | Client needs a public endpoint |

Stream **semantic events** (step started, tool called, approval needed, partial answer, done) rather than raw logs. Make streams resumable — include an event sequence number so a reconnecting client can ask for what it missed.

### Concurrency limits and rate limits

Provider limits are shared by every worker. The Anthropic API, for example, limits requests, input tokens, and output tokens per minute, uses a token-bucket algorithm, and can return 429s after sharp increases in usage even under the per-minute limits ([Rate limits](https://platform.claude.com/docs/en/api/rate-limits)). So:

- **Cap concurrency** with a global limiter (a semaphore or token bucket shared across workers), not just per process.
- **Ramp up gradually** after deploys and for bulk jobs instead of releasing a backlog all at once.
- **Separate budgets** for interactive and batch traffic so a backfill can't starve users.
- **Move offline work to batch APIs** where available: the Message Batches API is 50% cheaper, with most batches finishing within an hour.
- **Cap per-tenant concurrency** so one customer's burst doesn't block others.

### Scaling patterns

| Pattern | When |
|---|---|
| **Stateless workers + external state** | Default: scale workers horizontally on queue depth |
| **Per-session affinity** | When a task needs a warm sandbox or local files (coding agents) |
| **Fan-out / fan-in** | Parallel subagents or subtasks, joined when all finish ([Subagents](./subagents)) |
| **Separate pools** | Different hardware or limits for tool execution vs model calls |
| **Sandbox pools** | Pre-warmed containers for code execution, recycled per task |

### From harness to production

| Harness (dev) | Production |
|---|---|
| Loop in the CLI process | Loop in a worker, triggered by a queue |
| State in memory | State in a database after every step |
| User watches the terminal | Progress events over SSE/WebSocket, webhooks |
| Ctrl-C to stop | Cancel flag, timeouts, budgets |
| Retry by rerunning | Automatic retries, idempotency keys, durable execution |
| `print` logs | Traces and metrics ([Tracing, Cost, and Latency](./observability)) |
| Local API key | Secret manager, scoped credentials |

## Code example

A minimal worker that checkpoints after every step and honors cancellation. `queue`, `store`, and `events` stand for your real infrastructure:

```python
def worker_loop(queue, store, events, model, max_steps=30):
    while True:
        job = queue.receive(lease_seconds=300)
        state = store.load(job.task_id) or new_state(job)      # resume if checkpoint exists
        while state.status == "running":
            if store.cancel_requested(job.task_id):
                state.status = "cancelled"
                break
            if state.steps >= max_steps:
                state.status = "stopped_budget"
                break
            state = run_one_step(state, model)                 # one model call + its tools
            store.save(job.task_id, state)                     # checkpoint before moving on
            events.publish(job.task_id, {"seq": state.steps, "type": "step", "summary": state.last_summary})
            queue.extend_lease(job, seconds=300)                # heartbeat for long tasks
        store.save(job.task_id, state)
        events.publish(job.task_id, {"type": "done", "status": state.status})
        queue.ack(job)                                         # ack only after state is saved
```

`run_one_step` must use idempotency keys for any side-effecting tool, because a crash between the tool call and `store.save` means the step will run again.

## Common misconceptions

::: warning "Just raise the HTTP timeout"
Long requests break on proxies, deploys, and flaky client connections, and they tie up a server thread per task. Return a task id and stream progress instead.
:::

::: warning "The queue guarantees exactly-once"
Most queues deliver at least once. Duplicates happen; idempotent processing is your job.
:::

::: warning "Durable execution makes LLM calls deterministic"
It records their results so replays reuse them. The model calls themselves stay non-deterministic, which is exactly why they belong in activities rather than in workflow code.
:::

::: warning "More workers means more throughput"
Past the provider's rate limits, more workers mean more 429s. Size concurrency to your limits and budget.
:::

## Discussion questions

- Which tasks in your agent product need a live stream, and which only need a "done" notification?
- What happens in your design if a worker crashes after a tool sent an email but before the checkpoint was saved?
- How would you share one provider rate limit fairly between interactive users and a nightly batch job?
- When is a durable-execution engine worth the operational cost compared with a queue plus checkpoints?

## References

- Temporal, [Workflows](https://docs.temporal.io/workflows) and [What is durable execution?](https://temporal.io/blog/what-is-durable-execution)
- Anthropic, [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- Anthropic, [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- AWS Builders' Library, [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
