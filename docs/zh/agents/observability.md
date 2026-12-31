# 追踪、成本与延迟

> **一句话总结**：把每次 Agent 运行存成一条**追踪记录（trace）**。它是由 **span** 组成的一棵树，每次模型调用和工具调用各占一个 span，记下输入、输出、token 用量、耗时和错误。调试、计算每个任务的成本和延迟，都要靠追踪记录；在线评估和新的评估用例也从这里来。命名尽量遵循 OpenTelemetry GenAI 约定（仍处于开发阶段）。要降低延迟，可以用提示词缓存、让小模型处理子步骤、并行调用工具，以及流式输出。

## 背景与动机

Agent 在生产环境出问题时，用户的反馈通常是"答错了"或"等了好久"。原因就藏在 5–50 步中的某一步：可能是工具报了错而模型理解错了，可能是检索时取回了错误的文档，也可能是模型一直重复同一个调用。没有每一步的记录，你只能猜。

Agent 还让成本和延迟变得难以预测。聊天机器人每轮只调一次模型；Agent 想调多少次就调多少次，而且每次都要重新发送越来越长的上下文。不测量每一步的开销，就没法控制成本和延迟。

## 核心概念

### 追踪记录与 span

一条**追踪记录**对应一次从头到尾的运行（一个用户任务）。一个 **span** 是其中的一个操作，记录了起止时间，并且有父节点，所以 span 会组成一棵树：

```mermaid
flowchart TB
    A["invoke_agent<br/>6.2 秒"] --> C1["chat 模型<br/>1.1 秒"]
    A --> T1["execute_tool<br/>lookup 0.2 秒"]
    A --> T2["execute_tool<br/>lookup 0.2 秒"]
    A --> C2["chat 模型<br/>1.4 秒"]
    A --> T3["execute_tool<br/>calculator"]
    A --> C3["chat 模型<br/>1.0 秒"]
```

读一条追踪记录就能知道：哪一步失败了、哪一步慢、哪一步花钱多，以及模型做错决定时到底看到了什么。

### 记录什么

| 层级 | 字段 |
|---|---|
| **追踪记录（一次运行）** | 追踪 id、用户/会话 id（用代号，不用真实身份）、Agent 版本（提示词 + 工具 + 模型）、输入、最终输出、状态、总 token、成本、耗时、步数 |
| **模型调用 span** | 模型、请求参数、输入消息（或其引用）、输出内容、停止原因、输入 / 输出 / 缓存 token、延迟、流式时的首 token 时间 |
| **工具调用 span** | 工具名、调用 id、参数、结果（截断）、`is_error`、耗时、重试次数 |
| **反馈 / 评估** | 用户评分、在线 LLM 评审的分数，通过追踪 id 关联 |

记录哪些内容要想清楚：提示词和工具结果可能含有个人数据或密钥。要脱敏、截断、设置保留期限，并像管理生产数据库一样限制谁能访问追踪记录。

### OpenTelemetry GenAI 语义约定

[OpenTelemetry](https://opentelemetry.io/)（OTel）是追踪、指标和日志的通用标准，不绑定任何厂商。它的 **GenAI 语义约定（semantic conventions）** 为 LLM 和 Agent 的运行数据规定了统一的命名，让不同的 SDK 和后端可以互通。写这篇文章时，这些约定放在单独的仓库 [open-telemetry/semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai) 中，状态标为 **Development**（开发中），命名还可能变化。

当前规范中的例子：

| Span | `gen_ai.operation.name` | 建议的 span 名称 | 部分属性 |
|---|---|---|---|
| 模型推理 | `chat`（还有其他取值） | `{operation} {gen_ai.request.model}` | `gen_ai.provider.name`、`gen_ai.request.model`、`gen_ai.usage.input_tokens`、`gen_ai.usage.output_tokens`、`gen_ai.response.finish_reasons` |
| 工具执行 | `execute_tool` | `execute_tool {gen_ai.tool.name}` | `gen_ai.tool.name`、`gen_ai.tool.call.id` |
| Agent 调用 | `invoke_agent` | 取决于可用的属性 | `gen_ai.agent.name` |

规范还包括事件、指标（如 token 用量、操作耗时）、MCP，以及各厂商的专用约定（Anthropic、OpenAI、AWS Bedrock 等）。现在就用这些命名，以后约定稳定下来或者更换后端时，要返工的地方会更少。例如，Anthropic Python SDK 在注册了 OTel tracer provider 后，会为每个请求生成一个 span。

### 工具生态

OTel 数据可以导出到任何通用后端，但 LLM 专用工具还提供了适合查看对话的界面，并能直接用追踪记录建数据集、做评估：

| 工具 | 简介 |
|---|---|
| [LangSmith](https://docs.langchain.com/langsmith/home) | LangChain 推出的追踪、评估与提示词工程平台；支持多种框架，不限于 LangChain；可以用云端版、混合部署或自托管 |
| [Langfuse](https://github.com/langfuse/langfuse) | 开源（MIT，企业版目录除外）的 LLM 工程平台：追踪、提示词管理、评估、数据集；基于 OpenTelemetry；可自托管 |
| [Arize Phoenix](https://github.com/Arize-ai/phoenix) | 开源（Elastic License 2.0）的可观测与评估工具，基于 OpenTelemetry，用 OpenInference 做自动埋点 |

这些工具的功能变化很快，选型前请查看最新文档。重要的是数据模型，也就是追踪记录、span、用量和反馈，这在各个工具里都一样。

### token 与成本核算

每次调用的成本大致为：

$$
\text{cost} = \frac{t_\text{in} \cdot p_\text{in} + t_\text{cache-write} \cdot p_\text{cw} + t_\text{cache-read} \cdot p_\text{cr} + t_\text{out} \cdot p_\text{out}}{10^6}
$$

其中价格 $p$ 的单位是美元每百万 token。实践要点：

- **以 API 响应中的用量为准**，不要用自己估算的 token 数。在 Anthropic API 中，`usage.input_tokens` 只统计最后一个缓存断点*之后*的 token；总输入为 `cache_read_input_tokens + cache_creation_input_tokens + input_tokens`。
- **按任务汇总，不要按单次调用算。** 真正要看的是每成功完成一个任务要花多少钱，重试和失败的运行也要算进去。
- **步数增加时，Agent 的成本涨得比步数更快**，因为每次调用都要重新发送之前的整个对话。任务越长，[上下文压缩](/zh/agents/context-compaction)和缓存省得越多。
- **把价格放进配置**，并注明查价日期，因为价格会变。

### 降低延迟的办法

| 办法 | 作用 | 代价 |
|---|---|---|
| **提示词缓存（prompt caching）** | 重复使用不变的前缀（tools → system → messages）；读缓存更便宜也更快。在 Anthropic API 上，读缓存的价格只有基础输入价格的一小部分，而且不计入输入 token 的速率限制 | 前缀必须一个字节都不变；某一层改了，它后面的缓存就全部失效；写缓存更贵 |
| **子步骤用小模型** | 适合路由、分类、总结工具输出、简单的信息提取 | 需要单独评估；质量可能下降 |
| **并行工具调用** | 互不依赖的查询同时执行，不用每轮只查一个；还能减少和模型的往返次数 | 只适用于互不依赖的调用；有副作用时要小心 |
| **流式输出（streaming）** | 用户能更早看到进度和最先生成的内容；总耗时不变，但感觉上等得更短 | 客户端和错误处理更复杂 |
| **减少步数** | 更好的工具（一次调用就返回所需内容）、更好的提示词、先规划 | 要先做错误分析，才能找出哪些步骤是多余的 |
| **限制输出长度** | 生成时间主要取决于输出 token 的多少 | 可能把需要的内容截掉 |
| **批处理 API** | 用于离线工作（跑评估、补处理历史数据）：Anthropic 的 Message Batches API 便宜 50%，大多数批次在一小时内完成 | 不适合交互场景 |

要看 p50 和 p95，不能只看平均值。Agent 总有少数任务特别慢：一个循环了 30 步的任务，既占了账单的大头，也最容易被用户记住。

## 代码示例

项目 [`08-agent-evals`](/zh/projects/08-agent-evals) 里有一个特意写得很小的追踪器（一个写 JSONL 的上下文管理器），每一步都用它包起来：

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

`traces.jsonl` 的每一行是一个 span：

```json
{"trace_id": "parallel-sum#0", "span_id": "s112", "parent_id": "s111",
 "name": "chat scripted-fake", "start": 61.9, "end": 63.6, "duration_s": 1.7, "status": "ok",
 "attributes": {"gen_ai.operation.name": "chat", "gen_ai.request.model": "scripted-fake",
                "gen_ai.usage.input_tokens": 373, "gen_ai.usage.output_tokens": 65,
                "gen_ai.response.finish_reasons": ["tool_use"]}}
```

runner 从每个根 span 读取延迟，再把 `chat` span 里的用量加起来，算出每个用例的成本，失败的运行也会计入。因为命名已经和 OTel 一致，以后把这个追踪器换成 OTel SDK，只需要做简单的替换。

## 常见误区

::: warning "记录最终答案就够了"
最终答案只能告诉你*失败了*，不能告诉你*为什么*失败。调试 Agent 需要每一步的输入、输出和耗时。
:::

::: warning "看平均延迟就行"
Agent 总有少数任务特别慢。平均值看着不错，p95 却可能差十倍。要持续关注百分位数，以及对应任务跑了多少步。
:::

::: warning "看每次调用的成本就行"
真正要看的是每个*成功任务*的成本，重试、失败的运行，以及后面步骤中越来越长的上下文，都要算进去。
:::

::: warning "追踪只用于生产环境"
跑评估时也应该生成同样的追踪记录。分析评估中的失败，和调试生产问题用的是同一套工具。
:::

## 讨论问题

- 你的追踪记录中哪些字段可能包含个人数据？怎么脱敏又不影响调试？
- 如果每个任务的成本一夜之间翻倍，你会先看追踪记录中的哪些字段？
- 在你了解的某个 Agent 中，哪些步骤可以换成小模型？怎么确认质量没有下降？
- 什么情况下，流式输出*不能*让用户感觉更快？

## 参考资料

- OpenTelemetry, [GenAI semantic conventions repository](https://github.com/open-telemetry/semantic-conventions-genai)（状态：Development）
- Anthropic, [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Anthropic, [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)——输入 token 限制如何计算缓存
- Anthropic, [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [LangSmith 文档](https://docs.langchain.com/langsmith/home) · [Langfuse](https://github.com/langfuse/langfuse) · [Arize Phoenix](https://github.com/Arize-ai/phoenix)
- Hamel Husain, [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), 2024——关于保存追踪记录和查看数据
