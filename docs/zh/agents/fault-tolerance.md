# 容错

> **一句话总结**：在生产环境中，模型 API 会返回 429 和 5xx 错误，工具会超时，长任务会被中断。所有调用都要设超时；只重试可以安全重试的操作（用指数退避，加上随机抖动和上限）；用幂等键保证操作类工具重复执行也不会出问题；准备好备用方案和熔断器，出故障时还能提供部分功能；长任务要存检查点，中断后接着跑，不用从头再来；工具失败时，告诉模型哪里出了错、下一步该怎么做。

## 背景与动机

Agent 是一个分布式系统，而且处在中间的那个组件并不可靠。每个任务都要发起很多调用：调模型 API、调你的工具、调第三方服务，每次都可能失败。如果每个任务有 20 次调用、每次调用失败率 1%，大约 18% 的任务至少会遇到一次失败（$1 - 0.99^{20}$）。不做处理的话，这些任务都会失败（见[为什么 Agent Demo 一上线就不稳定](/zh/agents/why-demos-break)）。

和传统容错相比，Agent 有两点不同。第一，只要把错误说清楚，模型自己就能*处理*一部分：看到清楚的错误信息，它会改正后重试，任务不至于直接崩掉。第二，Agent 会执行有副作用的操作，所以不加判断地重试，可能会把邮件发两遍。

## 核心概念

### 先给失败分类

| 失败类型 | 例子 | 是否重试 | 由谁处理 |
|---|---|---|---|
| **基础设施临时故障** | 连接重置、超时、5xx、服务商过载 | 是，间隔逐次拉长 | Harness |
| **速率限制** | HTTP 429 | 是，如果服务端给了 `retry-after` 就按它等待 | Harness |
| **配额 / 账单** | 达到消费上限 | 否，重试也会一直失败 | Harness → 通知人 |
| **错误请求** | 400、schema 不合法、未知工具 | 否（同样的请求会再次失败） | 修代码 |
| **工具逻辑错误** | "商品不存在"、参数值不合法 | 不要盲目重试，交给模型决定 | 模型，根据返回的错误结果处理 |
| **模型层面** | 达到 `max_tokens` 被截断、拒绝回答、达到步数上限 | 视情况而定 | Harness 中设定的规则 |

以 Anthropic API 为例，`429 rate_limit_error`、`500 api_error`、`504 timeout_error` 和 `529 overloaded_error` 是不同的错误类型，429 可能带有 `retry-after` 响应头。如果是因为达到每月消费上限而返回 429，就没有 `retry-after`，重试也不会成功（[Errors](https://platform.claude.com/docs/en/api/errors)、[Rate limits](https://platform.claude.com/docs/en/api/rate-limits)）。

### 所有调用都设超时

每个外部调用都要有时间限制：模型调用、工具调用、整个任务。没有超时，一个卡住的连接会一直占着一个 worker。要设置：

- **单次调用超时**，按调用类型设定（查询：几秒；生成长文本：几分钟，并优先用流式）。
- **整个任务的预算**，限制耗时、步数和成本，避免一个失控的任务耗尽所有资源。

官方 SDK 通常有默认值，例如 Anthropic Python SDK 默认 10 分钟超时，并对部分错误默认重试两次（[Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)）。但你要清楚默认值是多少，并根据需要自己设置。

### 重试：指数退避 + 随机抖动

服务已经过载时还立刻重试，只会让过载更严重。AWS Builders' Library 的文章 [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter) 介绍了标准做法：

$$
\text{delay}_n = \text{random}\left(0,\ \min(\text{cap},\ \text{base} \cdot 2^{n})\right)
$$

- **指数（exponential）** 增长：每次等待的时间成倍变长，很快就能放慢节奏。
- **抖动（jitter）** 就是加一点随机性，让同一时刻失败的客户端错开，避免它们又一起重试。
- **等待时间上限和最大尝试次数**：控制总共要等多久。
- 服务端给出 **`retry-after`** 时按它来。
- **只在一层做重试。** AWS 文章的例子：五层调用、每层重试三次，最底层服务的负载可能放大到 $3^5 = 243$ 倍。

### 幂等工具与幂等键

只有执行两次和执行一次效果相同（即"幂等"），重试才是安全的。

- **读取类工具**（搜索、查询）本来就是幂等的。
- **操作类工具**（创建订单、发邮件、扣款）不是。可以用**幂等键（idempotency key）** 来解决：调用方为每个操作生成唯一的键，重试时继续用同一个键；服务端保存这个键第一次的结果，遇到重复请求就直接返回。例如 Stripe 的 API 接受 `Idempotency-Key` 请求头，用同一个键重试时，会返回已保存的响应；如果键相同但参数不同，请求会被拒绝（[Stripe 文档](https://docs.stripe.com/api/idempotent_requests)）。
- **根据任务信息生成键**，例如 `hash(task_id, step, tool, args)`，不要每次尝试都用新的随机值，否则每次重试看起来都是新请求。
- 如果下游 API 不支持幂等键，就自己维护一份已完成操作的记录，执行前先查。

### 备用方案与降级

| 策略 | 例子 |
|---|---|
| **备用模型（model fallback）** | 主模型过载 → 换另一个模型或区域重试；要先确认备用模型也能通过你的评估 |
| **备用工具** | 实时搜索失败 → 使用缓存结果，并标明可能过时 |
| **减少功能** | 不用出故障的工具，照常回答，并说明缺了什么 |
| **交接** | 转给人处理或放入队列，不要硬猜 |

降级要**让人看得到**：答案如果来自备用方案，应该告诉用户，也要写进追踪记录。

### 熔断器（circuit breaker）

如果某个依赖明显挂了，就先停一段时间不调用它。Martin Fowler 的 [Circuit Breaker](https://martinfowler.com/bliki/CircuitBreaker.html) 有三种状态：

```mermaid
stateDiagram-v2
    state "闭合" as Closed
    state "断开" as Open
    state "半开" as HalfOpen
    [*] --> Closed
    Closed --> Open: 失败达到阈值
    Open --> HalfOpen: 等待时间到
    HalfOpen --> Closed: 试探成功
    HalfOpen --> Open: 试探失败
```

断开期间，调用会立刻失败。对 Agent 来说，工具可以返回"搜索暂时不可用"，让模型换个办法，不用一直等到超时。AWS 的文章也提到了代价：有了熔断器，系统会在几种状态之间切换，可能很难测试。另一种选择是在本地限制重试次数（用令牌桶来控制）。

### 长任务的检查点（checkpointing）

一个 40 步的任务在第 35 步崩溃，不应该从第 1 步重来。每一步之后都把状态存下来，包括消息、工具结果和已完成的操作，这样 worker 就能接着跑。再配合幂等键，接着跑时就不会重复产生副作用。持久化执行（durable execution）引擎能自动做到这些；见[异步与事件驱动的 Agent 架构](/zh/agents/async-architecture)和[会话日志、恢复与中断](/zh/agents/sessions-interrupts)。

### 错误信息要告诉模型怎么改

如果工具失败的原因是模型能改正的，就把错误*作为工具结果*返回（`is_error: true`），不要抛异常。错误信息还要让模型知道接下来该做什么：

| 没用的 | 有用的 |
|---|---|
| `Error` | `Product 'purple widget' not found. Known products: blue widget, gizmo, red widget.` |
| `KeyError: 'date'` | `Missing required argument 'date' (format YYYY-MM-DD).` |
| `429` | `Search is rate-limited. Retry in 30 s or answer without search.` |

不要把堆栈、内部主机名这类底层信息传给模型。把它们记到日志里，只告诉模型对它有用的部分。见[写出模型好用的工具](/zh/agents/tool-design)。

## 代码示例

下面是一个重试辅助函数，等待时间完全随机（full jitter），支持 `retry-after`，并列出了哪些错误可以重试：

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

下面是一个幂等的操作类工具：

```python
def create_order(args, ctx):
    key = f"{ctx.task_id}:{ctx.step}:create_order"
    if (done := ctx.ledger.get(key)) is not None:
        return done                                  # repeat: return the first result
    order = orders_api.create(**args, idempotency_key=key)
    ctx.ledger.put(key, order.id)
    return order.id
```

在评估项目 [`08-agent-evals`](/zh/projects/08-agent-evals) 中，runner 遇到基础设施异常时，会把这次试验记为失败，自己不会崩溃；计算器遇到除以零时，会返回 `is_error` 结果并说明该怎么改，还有一个评估用例专门检查 Agent 能否正确处理这种情况。

## 常见误区

::: warning "什么都重试就行"
重试 400 只会再失败一次；重试非幂等操作，可能会重复执行；每一层都重试，负载会成倍增加。所以要先分类。
:::

::: warning "SDK 会处理重试，我就不用管了"
SDK 的重试只处理临时的 API 错误。它不会让你的工具变得幂等，不会给长任务存检查点，也不会告诉模型哪里出了错。
:::

::: warning "工具出错就应该抛异常"
异常会让循环崩溃。模型能处理的错误，应该作为工具结果返回，让它自己改正。
:::

::: warning "备用模型可以直接替换"
同样的提示词和工具，换个模型表现就可能不同。正式启用备用模型之前，先用它跑一遍你的评估。
:::

## 讨论问题

- 你的 Agent 有哪些工具带副作用？如果每个都被调用两次会怎样？
- 你的系统里目前有哪些地方在做重试？这些重试会不会成倍叠加？
- 要让一个 40 步的任务从第 35 步接着跑，你需要保存哪些状态？
- Agent 什么时候应该停止重试、交接给人？

## 参考资料

- AWS Builders' Library (Marc Brooker), [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- Martin Fowler, [CircuitBreaker](https://martinfowler.com/bliki/CircuitBreaker.html), 2014
- Stripe, [Idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- Anthropic, [API errors](https://platform.claude.com/docs/en/api/errors) 和 [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- Anthropic, [Python SDK——重试与超时](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
