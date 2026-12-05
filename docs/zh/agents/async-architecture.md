# 异步与事件驱动的 Agent 架构

> **一句话总结**：Agent 任务要跑几秒到几小时，所以不要在 Web 请求里直接运行它们。接收任务、放进队列、由 worker 运行 Agent 循环、每一步之后持久化状态，再通过 SSE 或 WebSocket 把进度推回给用户。用持久化执行（如 Temporal）或显式检查点让任务挺过崩溃和发布，用 webhook 和事件触发 Agent，并按模型服务商的速率限制控制并发。

## 背景与动机

开发阶段的 harness 在一个进程里跑一个 Agent，一个用户盯着终端看。崩了就重启。生产环境则不同：

- 任务的运行时间会超过 HTTP 超时、负载均衡器的空闲上限，或者用户的耐心。
- 大量任务同时运行，共享速率限制和预算。
- 进程会因为发布、自动扩缩容或崩溃而重启——而且是在任务中途。
- 工作常常由事件触发（新工单、构建失败、定时任务），而不是由人敲键盘触发。

Agent 循环本身几乎不变。变的是它周围的一切：循环在哪里运行、状态存在哪里、结果如何送回给等待的人。

## 核心概念

### 从请求/响应到作业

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

1. API 校验请求、创建任务记录、把作业入队，并立刻返回 `202 Accepted` 和任务 id。
2. **Worker** 取出作业，运行 Agent 循环。
3. 每一步之后，worker 把状态写入**状态存储**，并发布一个进度事件。
4. 客户端通过事件流跟踪进度、轮询 `GET /tasks/{id}`，或在任务完成时收到 webhook。

### 作业队列与 worker

| 关注点 | 做法 |
|---|---|
| **投递语义** | 大多数队列是"至少一次"（at-least-once）：同一个作业可能被投递两次（比如 worker 在确认前挂了）。要让处理过程幂等——见[容错](/zh/agents/fault-tolerance) |
| **可见性超时 / 租约** | 长时间运行的 Agent 作业必须续租（心跳），否则队列会在第一个 worker 还在跑时把它交给另一个 worker |
| **重试与死信** | 失败作业重试有限次数，然后移入死信队列（dead-letter queue）待查 |
| **优先级** | 交互式任务优先于批处理任务；用独立队列最简单 |
| **取消** | 保存一个取消标志，循环在步骤之间检查它；见[会话日志、恢复与中断](/zh/agents/sessions-interrupts) |

### 状态持久化与检查点

把 Agent 的状态当作数据，而不是进程里的变量：

- **存什么**：消息历史（或压缩后的形式）、工具结果、已完成的副作用及其幂等键、步数、已用预算、状态。
- **何时存**：每一步之后，在确认这一步完成之前。
- **如何续跑**：新的 worker 加载最新检查点，继续循环。由于已完成的操作都有记录，它们不会被重复执行。

越来越多的框架内置了这一能力——例如基于图的框架通常提供检查点器（checkpointer）（见[深入 LangGraph](/zh/agents/langgraph)）。

### 持久化执行（durable execution）

持久化执行引擎让"挺过崩溃并续跑"成为默认行为。[Temporal](https://docs.temporal.io/workflows) 是一个知名的例子：

- **Workflow** 是普通代码，其进度被记录在**事件历史（Event History）**中。崩溃之后，Temporal 重新运行 workflow 代码，并通过重放历史来恢复状态。
- 由于需要重放，workflow 代码必须是**确定性的**——不能直接读时钟、取随机数或发网络请求；SDK 提供了可安全重放的替代方式。
- **Activity** 负责副作用——API 调用、数据库写入、**LLM 调用**。Activity 的结果保存在历史中，重放时直接复用而不会重新执行。

对 Agent 来说，循环就是 workflow，每次模型调用和工具调用都是带有各自超时和重试策略的 activity。检查点、重试、定时器（"最多等待审批 3 天"）和可见性都不必自己写。代价是：多了一个需要运维的系统，并且要严格保持 workflow 代码的确定性。其他工作流引擎和云上的步骤函数（step function）服务也有类似的取舍。

### Webhook 与事件

事件驱动的 Agent 由别处发生的事情触发：

| 触发方式 | 例子 |
|---|---|
| **入站 webhook** | 新建了一个 issue → 分诊 Agent 给它打标签 |
| **消息或流事件** | CI 运行失败 → Agent 起草修复 |
| **定时** | 每晚 → Agent 汇总昨天的告警 |
| **人的响应** | 审批通过 → 暂停的 workflow 继续执行（[人在回路](/zh/agents/human-in-the-loop)） |

Webhook 处理器应当校验签名、快速返回（入队，而不是在请求里直接处理），并按事件 id 去重——发送方会重试，所以同一事件可能到达多次。别忘了事件内容是不可信输入（见[安全](/zh/agents/security)）。

### 向用户推送进度

| 机制 | 适用场景 | 说明 |
|---|---|---|
| **轮询** `GET /tasks/{id}` | 简单客户端、长任务 | 简单；增加延迟和负载 |
| **Server-Sent Events（SSE）** | 单向的进度和 token 流 | 普通 HTTP；Anthropic API 本身就用 SSE 做流式输出 |
| **WebSocket** | 双向：进度加上中断或审批 | 组件更多 |
| **Webhook / 通知** | 超长任务的"完成"回调 | 客户端需要一个公网端点 |

推送**语义化事件**（步骤开始、调用工具、需要审批、部分答案、完成），而不是原始日志。让事件流可续传——带上事件序号，客户端重连时可以请求错过的内容。

### 并发限制与速率限制

服务商的限制由所有 worker 共享。例如 Anthropic API 按每分钟请求数、输入 token 数和输出 token 数限流，采用令牌桶算法，而且在用量陡增时即使没超过每分钟限制也可能返回 429（[Rate limits](https://platform.claude.com/docs/en/api/rate-limits)）。因此：

- **用全局限流器控制并发**（跨 worker 共享的信号量或令牌桶），而不只是在单个进程内限制。
- **逐步放量**：发布之后、跑批量任务时，不要把积压一次性放出去。
- **交互流量和批处理流量分开预算**，避免数据回填把用户饿死。
- **离线工作尽量用批处理 API**：Message Batches API 便宜 50%，大多数批次在一小时内完成。
- **限制每个租户的并发**，避免一个客户的突发流量阻塞其他客户。

### 扩展模式

| 模式 | 适用场景 |
|---|---|
| **无状态 worker + 外部状态** | 默认选择：根据队列深度水平扩展 worker |
| **会话亲和** | 任务需要一个预热好的沙箱或本地文件时（编程 Agent） |
| **扇出 / 扇入（fan-out / fan-in）** | 并行的子 Agent 或子任务，全部完成后汇合（[子 Agent](/zh/agents/subagents)） |
| **独立资源池** | 工具执行与模型调用使用不同的硬件或限制 |
| **沙箱池** | 为代码执行预热容器，每个任务用完回收 |

### 从 harness 到生产

| Harness（开发） | 生产 |
|---|---|
| 循环跑在 CLI 进程里 | 循环跑在 worker 里，由队列触发 |
| 状态在内存中 | 每一步之后状态写入数据库 |
| 用户盯着终端 | 通过 SSE/WebSocket 推送进度事件、webhook |
| Ctrl-C 停止 | 取消标志、超时、预算 |
| 重新运行来重试 | 自动重试、幂等键、持久化执行 |
| `print` 日志 | 追踪与指标（[追踪、成本与延迟](/zh/agents/observability)） |
| 本地 API 密钥 | 密钥管理服务、限定范围的凭证 |

## 代码示例

一个最小的 worker，每一步之后保存检查点，并响应取消。`queue`、`store` 和 `events` 代表你实际的基础设施：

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

`run_one_step` 对任何有副作用的工具都必须使用幂等键，因为如果在工具调用和 `store.save` 之间崩溃，这一步会被重新执行。

## 常见误区

::: warning "把 HTTP 超时调大就行"
长请求会在代理、发布和不稳定的客户端连接上断掉，而且每个任务都占着一个服务器线程。应该返回任务 id，再推送进度。
:::

::: warning "队列保证恰好一次"
大多数队列是至少投递一次。重复一定会发生；幂等处理是你的责任。
:::

::: warning "持久化执行让 LLM 调用变得确定"
它记录调用结果，让重放时复用。模型调用本身仍然是不确定的——这正是它们应该放在 activity 里、而不是 workflow 代码里的原因。
:::

::: warning "worker 越多，吞吐越高"
超过服务商的速率限制后，worker 越多，429 越多。要按你的限额和预算来确定并发。
:::

## 讨论问题

- 你的 Agent 产品里，哪些任务需要实时流，哪些只需要一个"完成"通知？
- 在你的设计中，如果 worker 在工具已经发出邮件、但检查点还没保存时崩溃，会发生什么？
- 如何在交互用户和每晚的批处理任务之间公平地共享同一个服务商限额？
- 与"队列 + 检查点"相比，什么时候值得付出持久化执行引擎的运维成本？

## 参考资料

- Temporal, [Workflows](https://docs.temporal.io/workflows) 与 [What is durable execution?](https://temporal.io/blog/what-is-durable-execution)
- Anthropic, [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)
- Anthropic, [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- AWS Builders' Library, [Timeouts, retries, and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
