# 异步与事件驱动的 Agent 架构

> **一句话总结**：Agent 任务要跑几秒到几小时，所以不要在 Web 请求里直接运行它们。收到任务后放进队列，由 worker 运行 Agent 循环，每一步之后保存状态，再通过 SSE 或 WebSocket 把进度推给用户。用持久化执行（如 Temporal）或自己存检查点，这样遇到崩溃或发布，任务也能继续；用 webhook 和事件触发 Agent；并根据模型服务商的速率限制控制并发。

## 背景与动机

开发阶段的 Harness（运行时框架）在一个进程里跑一个 Agent，一个用户看着终端，崩了就重启。生产环境则不同：

- 任务跑得很久，可能超过 HTTP 超时、负载均衡器的空闲时间上限，或者用户愿意等的时间。
- 很多任务同时运行，共用速率限制和预算。
- 进程会因为发布、自动扩缩容或崩溃而重启，而这时任务可能只跑了一半。
- 任务常常由事件触发（新工单、构建失败、定时任务），不是有人在键盘前输入。

Agent 循环本身几乎不变，变的是它周围的一切：循环在哪里运行、状态存在哪里、结果怎么送到等待的人手里。

## 核心概念

### 从请求/响应到后台任务

```mermaid
flowchart LR
    C[客户端] -->|"POST /tasks"| A[API]
    A -->|入队| Q[(队列)]
    A -->|"202 + 任务 id"| C
    Q --> W1[Worker]
    Q --> W2[Worker]
    W1 <--> S[(状态存储)]
    W1 --> L["模型 API<br/>与工具"]
    W1 -->|事件| B[事件流]
    B -->|"SSE 或 WS"| C
```

1. API 校验请求、创建任务记录、把任务放进队列，并立刻返回 `202 Accepted` 和任务 id。
2. **Worker** 取出任务，运行 Agent 循环。
3. 每一步之后，worker 把状态写入**状态存储**，并发布一个进度事件。
4. 客户端可以通过事件流跟踪进度、定期查询 `GET /tasks/{id}`，或在任务完成时收到 webhook。

### 任务队列与 worker

| 要考虑的问题 | 做法 |
|---|---|
| **会不会重复投递** | 大多数队列保证"至少一次"（at-least-once）：同一个任务可能投递两次（比如 worker 还没确认就挂了）。所以处理过程要幂等，也就是重复执行也不会出问题，见[容错](/zh/agents/fault-tolerance) |
| **可见性超时 / 租约** | 队列只在一段时间内把任务留给一个 worker。Agent 任务跑得久，必须定期续租（心跳），否则第一个 worker 还在跑，队列就会把任务交给另一个 worker |
| **重试与死信** | 失败的任务只重试有限次数，还不行就移入死信队列（dead-letter queue），等人排查 |
| **优先级** | 用户在等的交互式任务排在批处理任务前面；最简单的办法是分成不同的队列 |
| **取消** | 保存一个取消标志，循环在每两步之间检查它；见[会话日志、恢复与中断](/zh/agents/sessions-interrupts) |

### 保存状态与检查点

Agent 的状态要当成数据存起来，不要只放在进程的变量里：

- **存什么**：消息历史（或压缩后的形式）、工具结果、已完成的副作用及其幂等键、步数、已用预算、状态。
- **什么时候存**：每一步之后，在确认这一步完成之前。
- **怎么接着跑**：新的 worker 加载最新检查点，继续循环。已完成的操作都有记录，所以不会重复执行。

越来越多的框架自带这个功能，例如用图来组织流程的框架通常提供检查点保存器（checkpointer）（见[深入 LangGraph](/zh/agents/langgraph)）。

### 持久化执行（durable execution）

有了持久化执行引擎，任务崩溃后默认就能接着跑。[Temporal](https://docs.temporal.io/workflows) 是一个知名的例子：

- **Workflow** 就是普通代码，运行进度会记录在**事件历史（Event History）** 里。崩溃之后，Temporal 重新运行 workflow 代码，并回放历史来恢复状态。
- 因为要回放，workflow 代码必须是**确定性的**，也就是每次运行的结果都一样。所以不能直接读时钟、取随机数或发网络请求；SDK 提供了可以安全回放的替代写法。
- **Activity** 负责有副作用的操作：API 调用、数据库写入、**LLM 调用**。Activity 的结果保存在历史中，回放时直接拿来用，不会重新执行。

对 Agent 来说，循环就是 workflow，每次模型调用和工具调用都是一个 activity，各有自己的超时和重试规则。检查点、重试、定时器（"最多等待审批 3 天"）和运行状态查看都不用自己写。代价是：多了一个系统要运维，还要一直保证 workflow 代码是确定性的。其他工作流引擎和云上的步骤函数（step function）服务也有类似的优缺点。

### Webhook 与事件

事件驱动的 Agent 由其他地方发生的事情触发：

| 触发方式 | 例子 |
|---|---|
| **收到 webhook** | 有人新建了 issue → 负责分类的 Agent 给它打标签 |
| **消息或流事件** | CI 运行失败 → Agent 起草修复 |
| **定时** | 每晚 → Agent 汇总昨天的告警 |
| **人的回应** | 审批通过 → 暂停的 workflow 继续执行（[人工介入](/zh/agents/human-in-the-loop)） |

处理 webhook 时，要校验签名、快速返回（先放进队列，不要在请求里直接处理），并按事件 id 去重，因为发送方会重试，同一个事件可能收到多次。别忘了，事件内容也是不可信输入（见[安全](/zh/agents/security)）。

### 向用户推送进度

| 机制 | 适用场景 | 说明 |
|---|---|---|
| **轮询** `GET /tasks/{id}` | 简单客户端、长任务 | 实现简单；但会增加延迟和负载 |
| **Server-Sent Events（SSE）** | 单向的进度和 token 流 | 普通 HTTP；Anthropic API 本身就用 SSE 做流式输出 |
| **WebSocket** | 双向：既推送进度，也接收中断或审批 | 实现更复杂 |
| **Webhook / 通知** | 超长任务完成后的回调 | 客户端需要一个公网能访问的地址 |

推送**有明确含义的事件**（步骤开始、调用工具、需要审批、部分答案、完成），不要直接推原始日志。事件流还要能断点续传：给每个事件带上序号，客户端重连时就能请求错过的内容。

### 并发限制与速率限制

所有 worker 共用服务商给的限额。例如 Anthropic API 按每分钟请求数、输入 token 数和输出 token 数限流，用的是令牌桶算法；如果用量突然大幅增加，即使没超过每分钟的限制，也可能返回 429（[Rate limits](https://platform.claude.com/docs/en/api/rate-limits)）。因此：

- **用全局限流器控制并发**（所有 worker 共用的信号量或令牌桶），不要只在单个进程内限制。
- **慢慢加量**：发布之后、跑批量任务时，不要把积压的任务一次性全放出去。
- **交互任务和批处理任务分开算预算**，避免补处理历史数据时占满限额，影响正在使用的用户。
- **离线工作尽量用批处理 API**：Message Batches API 便宜 50%，大多数批次在一小时内完成。
- **限制每个租户的并发**，避免一个客户的请求突然变多，把其他客户堵住。

### 扩展模式

| 模式 | 适用场景 |
|---|---|
| **无状态 worker + 外部状态** | 默认选择：队列里积压的任务多了，就增加 worker |
| **会话固定到同一个 worker** | 任务需要用到已经启动好的沙箱或本地文件时（编程 Agent） |
| **并行分发 / 汇总（fan-out / fan-in）** | 并行运行子 Agent 或子任务，全部完成后汇总（[子 Agent](/zh/agents/subagents)） |
| **独立资源池** | 执行工具和调用模型需要不同的硬件或限制 |
| **沙箱池** | 提前启动好执行代码用的容器，每个任务用完就回收 |

### 从 Harness 到生产

| Harness（开发） | 生产 |
|---|---|
| 循环跑在 CLI 进程里 | 循环跑在 worker 里，由队列触发 |
| 状态在内存中 | 每一步之后把状态写入数据库 |
| 用户看着终端 | 通过 SSE/WebSocket 推送进度事件、webhook |
| Ctrl-C 停止 | 取消标志、超时、预算 |
| 手动重新运行 | 自动重试、幂等键、持久化执行 |
| `print` 日志 | 追踪记录与指标（[追踪、成本与延迟](/zh/agents/observability)） |
| 本地 API 密钥 | 密钥管理服务、限定范围的凭证 |

## 代码示例

下面是一个最简单的 worker，每一步之后保存检查点，并支持取消。`queue`、`store` 和 `events` 代表你实际使用的基础设施：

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

在 `run_one_step` 里，只要工具有副作用，就必须使用幂等键。因为如果工具已经调用、但还没执行到 `store.save` 就崩溃了，这一步会重新执行。

## 常见误区

::: warning "把 HTTP 超时调大就行"
请求时间太长，经过代理、遇到发布或客户端网络不稳时都可能断掉，而且每个任务都占着一个服务器线程。应该先返回任务 id，再推送进度。
:::

::: warning "队列保证恰好一次"
大多数队列只保证至少投递一次。重复是会发生的，保证处理过程幂等是你自己的事。
:::

::: warning "持久化执行让 LLM 调用变得确定"
它只是把调用结果记下来，回放时直接用。模型调用本身的结果仍然不确定，所以才要放在 activity 里，不能放在 workflow 代码里。
:::

::: warning "worker 越多，吞吐越高"
超过服务商的速率限制后，worker 越多，429 也越多。并发开多大，要看你的限额和预算。
:::

## 讨论问题

- 你的 Agent 产品里，哪些任务需要实时推送进度，哪些只需要一个"完成"通知？
- 在你的设计中，如果 worker 在工具已经发出邮件、但检查点还没保存时崩溃，会发生什么？
- 在线用户和每晚的批处理任务共用一个服务商限额，怎么分才公平？
- 和"队列 + 检查点"相比，什么时候值得为持久化执行引擎付出更多运维成本？

## 参考资料

- Temporal, [Workflows](https://docs.temporal.io/workflows) 与 [What is durable execution?](https://temporal.io/blog/what-is-durable-execution)
- Anthropic, [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- Anthropic, [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- AWS Builders' Library, [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
