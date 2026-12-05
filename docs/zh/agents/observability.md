# 追踪、成本与延迟

> **一句话总结**：把每次 Agent 运行记录为一条**追踪（trace）**：由**span** 组成的一棵树，每次模型调用和工具调用各占一个 span，带上输入、输出、token 用量、耗时和错误。追踪是调试的依据，是计算每个任务成本和延迟的来源，也是在线评估和新评估用例的来源。尽量遵循 OpenTelemetry GenAI 约定（仍处于开发阶段），并用提示词缓存、子步骤用小模型、并行工具调用和流式输出来降低延迟。

## 背景与动机

Agent 在生产环境出问题时，用户的反馈通常是"答错了"或"等了好久"。原因藏在 5–50 步的某处：工具返回了一个模型误读的错误，检索步骤取回了错误的文档，模型在同一个调用上来回打转。没有逐步记录，你只能猜。

Agent 还让成本和延迟变得难以预测。聊天机器人每轮只调一次模型；Agent 想调多少次就调多少次，而且每次都要重新发送越来越长的上下文。不按步骤度量，就无法控制。

## 核心概念

### 追踪与 span

一条**追踪**是一次端到端运行（一个用户任务）。一个 **span** 是其中一个计时的操作，有父节点，所以 span 组成一棵树：

```mermaid
flowchart TB
    A["invoke_agent<br/>6.2 秒"] --> C1["chat 模型<br/>1.1 秒"]
    A --> T1["execute_tool<br/>lookup 0.2 秒"]
    A --> T2["execute_tool<br/>lookup 0.2 秒"]
    A --> C2["chat 模型<br/>1.4 秒"]
    A --> T3["execute_tool<br/>calculator"]
    A --> C3["chat 模型<br/>1.0 秒"]
```

读一条追踪就能回答：哪一步失败了、哪一步慢、哪一步贵，以及模型做出错误决策时到底看到了什么。

### 记录什么

| 层级 | 字段 |
|---|---|
| **追踪（一次运行）** | 追踪 id、用户/会话 id（假名化）、Agent 版本（提示词 + 工具 + 模型）、输入、最终输出、状态、总 token、成本、耗时、步数 |
| **模型调用 span** | 模型、请求参数、输入消息（或其引用）、输出内容、停止原因、输入 / 输出 / 缓存 token、延迟、流式时的首 token 时间 |
| **工具调用 span** | 工具名、调用 id、参数、结果（截断）、`is_error`、耗时、重试次数 |
| **反馈 / 评估** | 用户评分、在线评审分数，通过追踪 id 关联 |

对内容要有意识地处理：提示词和工具结果可能含有个人数据或密钥。要脱敏、截断、设置保留期限，并像对待生产数据库一样限制对追踪数据的访问。

### OpenTelemetry GenAI 语义约定

[OpenTelemetry](https://opentelemetry.io/)（OTel）是与厂商无关的追踪、指标和日志标准。它的 **GenAI 语义约定（semantic conventions）** 为 LLM 和 Agent 的遥测数据定义了通用命名，让不同的 SDK 和后端可以互通。截至撰写时，这些约定放在独立仓库 [open-telemetry/semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai) 中，状态标为 **Development**——命名仍可能变化。

当前规范中的例子：

| Span | `gen_ai.operation.name` | 建议的 span 名称 | 部分属性 |
|---|---|---|---|
| 模型推理 | `chat`（还有其他取值） | `{operation} {gen_ai.request.model}` | `gen_ai.provider.name`、`gen_ai.request.model`、`gen_ai.usage.input_tokens`、`gen_ai.usage.output_tokens`、`gen_ai.response.finish_reasons` |
| 工具执行 | `execute_tool` | `execute_tool {gen_ai.tool.name}` | `gen_ai.tool.name`、`gen_ai.tool.call.id` |
| Agent 调用 | `invoke_agent` | 取决于可用的属性 | `gen_ai.agent.name` |

规范还涵盖事件、指标（如 token 用量、操作耗时）、MCP，以及各厂商的专用约定（Anthropic、OpenAI、AWS Bedrock 等）。现在就采用这些命名，等约定稳定、或者更换后端时，返工会少很多。例如，Anthropic Python SDK 在注册了 OTel tracer provider 后，会为每个请求生成一个 span。

### 工具生态

OTel 数据可以导出到任何通用后端，但 LLM 专用工具额外提供了为对话设计的追踪查看器，以及构建在追踪之上的数据集和评估功能：

| 工具 | 简介 |
|---|---|
| [LangSmith](https://docs.langchain.com/langsmith/home) | LangChain 推出的追踪、评估与提示词工程平台；支持多种框架，不限于 LangChain；可云端、混合或自托管 |
| [Langfuse](https://github.com/langfuse/langfuse) | 开源（MIT，企业版目录除外）的 LLM 工程平台：追踪、提示词管理、评估、数据集；基于 OpenTelemetry；可自托管 |
| [Arize Phoenix](https://github.com/Arize-ai/phoenix) | 开源（Elastic License 2.0）的可观测与评估工具，基于 OpenTelemetry，用 OpenInference 做自动埋点 |

这些工具的功能变化很快，选型前请查看最新文档。重要的是数据模型——追踪、span、用量、反馈——它们都是相通的。

### token 与成本核算

每次调用的成本大致为：

$$
\text{cost} = \frac{t_\text{in} \cdot p_\text{in} + t_\text{cache-write} \cdot p_\text{cw} + t_\text{cache-read} \cdot p_\text{cr} + t_\text{out} \cdot p_\text{out}}{10^6}
$$

其中价格 $p$ 的单位是美元每百万 token。实践要点：

- **以 API 响应中的用量为准**，而不是自己估算的 token 数。在 Anthropic API 中，`usage.input_tokens` 只统计最后一个缓存断点*之后*的 token；总输入为 `cache_read_input_tokens + cache_creation_input_tokens + input_tokens`。
- **按任务汇总，而不是按调用。**真正重要的是每个成功任务的成本，包括重试和失败的运行。
- **Agent 成本随步数超线性增长**，因为每次调用都要重新发送之前的整个对话。长任务正是[上下文压缩](/zh/agents/context-compaction)和缓存发挥作用的地方。
- **把价格放进配置**，并注明查价日期。价格会变。

### 降低延迟的抓手

| 抓手 | 作用 | 代价 |
|---|---|---|
| **提示词缓存（prompt caching）** | 复用稳定的前缀（tools → system → messages）；缓存读取更便宜也更快。在 Anthropic API 上，缓存读取按基础输入价格的一小部分计费，且不计入输入 token 的速率限制 | 前缀必须逐字节不变；某一层的变动会让其后所有内容失效；写缓存更贵 |
| **子步骤用小模型** | 路由、分类、总结工具输出、简单抽取 | 需要单独评估；质量可能下降 |
| **并行工具调用** | 相互独立的查询并发执行，而不是每轮一个；同时减少模型往返次数 | 仅适用于相互独立的调用；有副作用时要小心 |
| **流式输出（streaming）** | 用户能提前看到进度和最初的 token；总耗时不变，但感知延迟降低 | 客户端和错误处理更复杂 |
| **减少步数** | 更好的工具（一次调用就返回所需内容）、更好的提示词、先规划 | 需要做错误分析才能找到浪费的步骤 |
| **限制输出长度** | 输出 token 决定了大部分生成时间 | 可能截断必要内容 |
| **批处理 API** | 用于离线工作（评估运行、数据回填）：Anthropic 的 Message Batches API 便宜 50%，大多数批次在一小时内完成 | 不适合交互场景 |

要看 p50 和 p95，而不只是均值。Agent 的延迟有长尾：一个循环了 30 步的任务，既主导了账单，也主导了用户的印象。

## 代码示例

项目 [`08-agent-evals`](/zh/projects/08-agent-evals) 里有一个刻意写得很小的追踪器（一个写 JSONL 的上下文管理器），用它包裹每一步：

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
                             **{"gen_ai.tool.name": use.name, "gen_ai.tool.call.id": use.id}):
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

runner 从每条追踪的根 span 读取延迟，并把用量累加成每个用例的成本。因为命名已经对齐，把这个追踪器换成 OTel SDK 只是机械性的改动。

## 常见误区

::: warning "记录最终答案就够了"
最终答案只能告诉你*失败了*，不能告诉你*为什么*。调试 Agent 需要每一步的输入、输出和耗时。
:::

::: warning "看平均延迟就行"
Agent 的延迟是长尾分布。漂亮的均值可能掩盖一个差了十倍的 p95。要追踪百分位数，以及背后的步数。
:::

::: warning "每次调用的成本就是指标"
重要的是每个*成功任务*的成本，包括重试、失败的运行，以及后续步骤中不断增长的上下文。
:::

::: warning "追踪只用于生产环境"
评估运行也应该产生同样的追踪。对评估失败做错误分析，用的正是调试生产问题的同一套工具。
:::

## 讨论问题

- 你的追踪中哪些字段可能包含个人数据？如何脱敏又不影响调试？
- 如果每个任务的成本一夜之间翻倍，你会先看追踪中的哪些字段？
- 在你了解的某个 Agent 中，哪些步骤可以换成小模型？如何确认质量没有下降？
- 什么情况下流式输出*不能*改善感知延迟？

## 参考资料

- OpenTelemetry, [GenAI semantic conventions repository](https://github.com/open-telemetry/semantic-conventions-genai)（状态：Development）
- Anthropic, [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Anthropic, [Rate limits](https://platform.claude.com/docs/en/api/rate-limits)——缓存感知的输入 token 限制
- Anthropic, [Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [LangSmith 文档](https://docs.langchain.com/langsmith/home) · [Langfuse](https://github.com/langfuse/langfuse) · [Arize Phoenix](https://github.com/Arize-ai/phoenix)
- Hamel Husain, [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), 2024——关于记录追踪和查看数据
