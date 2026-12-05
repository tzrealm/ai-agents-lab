# 容错

> **一句话总结**：在生产环境中，模型 API 会返回 429 和 5xx 错误，工具会超时，长任务会被中断。给一切都设超时；只重试可以安全重试的操作（用指数退避、抖动和上限）；用幂等键让操作类工具具备幂等性；用降级方案和熔断器优雅降级；为长任务设检查点，使其能续跑而不是重来——工具失败时，告诉模型哪里出了错、下一步该怎么做。

## 背景与动机

Agent 是一个中间夹着不可靠组件的分布式系统。每个任务都要发起很多调用——调模型 API、调你的工具、调第三方服务——每次调用都可能失败。如果每个任务有 20 次调用、每次调用失败率 1%，大约 18% 的任务至少会遇到一次失败（$1 - 0.99^{20}$）。不做处理的话，这些都会变成失败的任务（见[为什么 Agent Demo 一落地就不稳定](/zh/agents/why-demos-break)）。

Agent 给传统容错带来了两点变化。第一，如果错误报告得好，模型本身就能*处理*一部分错误：一条清晰的错误信息能把一次崩溃变成一次修正后的重试。第二，Agent 会执行有副作用的操作，所以天真的重试可能会把邮件发两遍。

## 核心概念

### 先给失败分类

| 失败类型 | 例子 | 是否重试 | 由谁处理 |
|---|---|---|---|
| **瞬时基础设施故障** | 连接重置、超时、5xx、服务商过载 | 是，带退避 | Harness |
| **速率限制** | HTTP 429 | 是，如果服务端给了 `retry-after` 就按它等待 | Harness |
| **配额 / 账单** | 达到消费上限 | 否——重试会一直失败 | Harness → 通知人 |
| **错误请求** | 400、schema 不合法、未知工具 | 否（同样的请求会再次失败） | 修代码 |
| **工具逻辑错误** | "商品不存在"、参数值不合法 | 不要盲目重试——交给模型决定 | 模型，通过错误结果 |
| **模型层面** | 触及 `max_tokens` 截断、拒绝回答、达到步数上限 | 视情况而定 | Harness 策略 |

以 Anthropic API 为例，`429 rate_limit_error`、`500 api_error`、`504 timeout_error` 和 `529 overloaded_error` 是不同的错误类型，429 可能带有 `retry-after` 响应头。因达到月度消费上限而返回的 429 没有 `retry-after`，重试也不会成功（[Errors](https://platform.claude.com/docs/en/api/errors)、[Rate limits](https://platform.claude.com/docs/en/api/rate-limits)）。

### 处处设超时

每个外部调用都需要截止时间：模型调用、工具调用、整个任务。没有超时，一个挂起的连接会永远占住一个 worker。要设置：

- **单次调用超时**，按调用类型设定（查询：秒级；长文本生成：分钟级，并优先用流式）。
- **任务级预算**，限制耗时、步数和成本，避免一个失控的任务耗尽所有资源。

官方 SDK 通常有默认值——Anthropic Python SDK 默认 10 分钟超时，并对部分错误默认重试两次（[Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)）——但要清楚这些默认值是什么，并有意识地覆盖它们。

### 指数退避 + 抖动的重试

对一个已经过载的服务立刻重试，只会让过载更严重。AWS Builders' Library 的文章 [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter) 描述了标准做法：

$$
\text{delay}_n = \text{random}\left(0,\ \min(\text{cap},\ \text{base} \cdot 2^{n})\right)
$$

- **指数（exponential）**增长能快速退让。
- **抖动（jitter）**（即随机性）把同一时刻失败的客户端打散，避免它们同步重试。
- **上限和最大重试次数**限制总等待时间。
- 服务端给出 **`retry-after`** 时按它来。
- **只在一层做重试。**AWS 文章的例子：五层调用、每层重试三次，最底层服务的负载可能被放大 $3^5 = 243$ 倍。

### 幂等工具与幂等键

只有当操作执行两次与执行一次效果相同时，重试才是安全的。

- **读取类工具**（搜索、查询）天然幂等。
- **操作类工具**（创建订单、发邮件、扣款）不是。用**幂等键（idempotency key）**让它们幂等：调用方为每个逻辑操作生成唯一的键；服务端保存该键对应的第一次结果，重复请求时直接返回。例如 Stripe 的 API 接受 `Idempotency-Key` 请求头，对同一个键的重试返回已保存的响应，并拒绝参数不同却复用同一个键的请求（[Stripe 文档](https://docs.stripe.com/api/idempotent_requests)）。
- **从任务派生键**，例如 `hash(task_id, step, tool, args)`，而不是每次尝试都生成新的随机值——否则每次重试看起来都是新请求。
- 如果下游 API 不支持幂等键，就自己维护一份已完成操作的记录，执行前先查。

### 降级方案与优雅降级

| 策略 | 例子 |
|---|---|
| **模型降级（model fallback）** | 主模型过载 → 换另一个模型或区域重试；先确认你的评估在降级模型上也能通过 |
| **工具降级** | 实时搜索失败 → 使用缓存结果，并标注可能过时 |
| **能力降级** | 在缺少失败工具的情况下作答，并说明缺了什么 |
| **转交** | 升级给人或放入队列，而不是硬猜 |

降级要**可见**：用户（以及你的追踪数据）应当知道答案来自降级路径。

### 熔断器（circuit breaker）

如果某个依赖明显挂了，就暂停调用它一段时间。Martin Fowler 的 [Circuit Breaker](https://martinfowler.com/bliki/CircuitBreaker.html) 有三种状态：

```mermaid
stateDiagram-v2
    state "关闭" as Closed
    state "打开" as Open
    state "半开" as HalfOpen
    [*] --> Closed
    Closed --> Open: 失败达到阈值
    Open --> HalfOpen: 重置超时
    HalfOpen --> Closed: 试探成功
    HalfOpen --> Open: 试探失败
```

断开期间调用会快速失败——对 Agent 来说，工具可以返回"搜索暂时不可用"，让模型选择其他路径，而不是傻等超时。AWS 的文章也指出了一个取舍：熔断器引入了难以测试的模态行为，本地重试预算（用令牌桶限制重试）是另一种选择。

### 长任务的检查点（checkpointing）

一个 40 步的任务在第 35 步崩溃，不应该从第 1 步重来。每一步之后都持久化状态——消息、工具结果、哪些操作已完成——这样 worker 就能续跑。配合幂等键，续跑永远不会重复副作用。持久化执行（durable execution）引擎把这种模式自动化了；见[异步与事件驱动的 Agent 架构](/zh/agents/async-architecture)和[会话日志、恢复与中断](/zh/agents/sessions-interrupts)。

### 给模型可操作的错误信息

如果工具失败的原因是模型能修正的，就把错误*作为工具结果*返回（`is_error: true`），而不是抛异常。并且让它可操作：

| 没用的 | 可操作的 |
|---|---|
| `Error` | `Product 'purple widget' not found. Known products: blue widget, gizmo, red widget.` |
| `KeyError: 'date'` | `Missing required argument 'date' (format YYYY-MM-DD).` |
| `429` | `Search is rate-limited. Retry in 30 s or answer without search.` |

不要把基础设施的噪声（堆栈、内部主机名）喂给模型；把它们记到日志里，只把模型能据以行动的部分告诉它。见[写出模型好用的工具](/zh/agents/tool-design)。

## 代码示例

一个带完全抖动（full jitter）、支持 `retry-after`、并区分可重试错误的重试辅助函数：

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

以及一个幂等的操作类工具：

```python
def create_order(args, ctx):
    key = f"{ctx.task_id}:{ctx.step}:create_order"
    if (done := ctx.ledger.get(key)) is not None:
        return done                                  # repeat: return the first result
    order = orders_api.create(**args, idempotency_key=key)
    ctx.ledger.put(key, order.id)
    return order.id
```

在评估项目 [`08-agent-evals`](/zh/projects/08-agent-evals) 中，runner 把基础设施异常记为失败的试验而不是直接崩溃；计算器在除以零时返回一个可操作的 `is_error` 结果，并有一个评估用例检查 Agent 是否正确处理了它。

## 常见误区

::: warning "什么都重试就行"
重试 400 会以同样的方式失败；重试非幂等操作可能造成重复；每一层都重试会放大负载。先分类。
:::

::: warning "SDK 会处理重试，我就不用管了"
SDK 的重试只覆盖瞬时的 API 错误。它不会让你的工具变得幂等，不会给长任务设检查点，也不会告诉模型哪里出了错。
:::

::: warning "工具出错就应该抛异常"
异常会让循环崩溃。模型能据以行动的错误，应当作为工具结果返回，让它自行修正。
:::

::: warning "降级模型可以直接替换"
不同模型对同样的提示词和工具表现不同。依赖降级模型之前，先在它上面跑一遍你的评估。
:::

## 讨论问题

- 你的 Agent 有哪些工具带副作用？如果每个都被调用两次会怎样？
- 你的系统里目前有哪些地方在做重试？它们会相互放大吗？
- 要让一个 40 步的任务从第 35 步续跑，你需要持久化哪些状态？
- Agent 什么时候应该停止重试、转交给人？

## 参考资料

- AWS Builders' Library (Marc Brooker), [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- Martin Fowler, [CircuitBreaker](https://martinfowler.com/bliki/CircuitBreaker.html), 2014
- Stripe, [Idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- Anthropic, [API errors](https://platform.claude.com/docs/en/api/errors) 和 [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- Anthropic, [Python SDK——重试与超时](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
