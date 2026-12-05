# 写出模型好用的工具

> **一句话总结**：工具定义就是一段**提示词**，而模型是它唯一的读者。好工具有清晰无歧义的名字、像给新同事写文档一样的描述、收得很紧的 Schema（枚举、必填字段）、只把 token 花在下一步真正需要的信息上的输出，以及能告诉模型怎么改的错误信息。围绕任务设计少量工具，而不是一个 API 端点对应一个工具。

## 背景与动机

当 Agent 选错了工具、传了格式错误的参数、或者被 40 KB 的返回结果淹没时，人的第一反应往往是怪模型。但问题通常出在工具上。模型读不到你的代码，没法问你问题，也看不了 API 文档——它只能根据 `name`、`description` 和 `input_schema` 做决定，然后基于你返回的文本继续推理。

Anthropic 的文档把详尽的描述称为"迄今为止影响工具效果最重要的因素"（[定义工具](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)），其工程博客 [Writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents) 也提到，对工具描述的小幅改进带来了评测结果的大幅提升。所以要把工具定义当作"贴近代码的提示词"：评审它、测试它、迭代它。

## 核心概念

### 工具可能在哪里出错

```mermaid
flowchart LR
    S[选择工具] --> F[填写参数]
    F --> R[读取输出]
    R --> N[下一步]
    S -.-> E1[名字和描述]
    F -.-> E2[Schema 和示例]
    R -.-> E3[输出大小<br/>和错误]
```

每个阶段都有自己的调节杠杆。下表把常见症状和对应的修法对应起来。

| 对话记录里的症状 | 可能原因 | 修法 |
|---|---|---|
| 调错工具，或根本不调 | 名字/描述重叠或含糊 | 改名，写明"何时用 / 何时别用" |
| 自己编参数格式 | 无类型的字符串、没有示例 | 枚举、`format`、带例子的描述、`input_examples` |
| 反复调用同一个工具 | 错误只说"失败"，没有提示 | 可操作的错误信息 |
| 上下文很快被撑满 | 工具把整条记录全倒出来 | 过滤、分页、截断、`response_format` |
| 一个任务调用很多次 | 一个端点一个工具 | 合并成任务级工具 |

### 名字：无歧义、带命名空间

- 用模型自然会想到的动词和名词：`search_orders`，而不是 `query_v2`。
- 工具跨多个服务时，用前缀做命名空间（namespacing）：`github_list_prs`、`slack_send_message`。工具越多、越是按需加载，这一点越重要。工程博客提到，前缀式和后缀式命名对不同模型的效果可能不同——要实际测试。
- 参数名同样重要：`user_id` 优于 `user`；`start_date` 优于 `from`。

### 描述就是文档

像给新入职的同事讲解那样写每一段描述。Anthropic 建议每个工具至少写 3–4 句话，覆盖：

1. 它做什么、返回什么。
2. 什么时候用——以及什么时候**不该**用。
3. 每个参数的含义，以及它如何影响行为。
4. 注意事项和限制（覆盖范围、单位、限流、*不*返回哪些信息）。

### Schema：让类型系统替你说话

- 真正必需的字段标为 `required`；可选字段给出合理默认值，并在描述里写明。
- 封闭集合用 `enum`（`"unit": {"enum": ["celsius", "fahrenheit"]}`），而不是指望模型猜对拼写。
- 明确写出格式（`"format": "date"`、"ISO 8601"、"金额以分为单位"）。
- 对复杂或嵌套的入参，添加 `input_examples`——符合 Schema 的示例输入。每个示例都会消耗输入 token，只给确实需要的工具加。
- 当错误入参代价很高时，开启 `strict: true`（见[工具调用](./tool-calling)）。

### 输出：高信号、少 token

工具输出会进入上下文窗口，并在之后的每次调用里一直占着位置。只返回下一步需要的内容：

- 优先返回有意义的字段（`name`、`status`、`url`），而不是不透明的内部字段（`uuid`、`mime_type`）——除非后续调用确实要用这个 id。
- 设置合理默认值来分页、过滤和截断——截断时要明说，并建议更窄的查询。工程博客提到 Claude Code 默认把单次工具响应限制在 25,000 token。
- 可以考虑加一个 `response_format` 参数（例如 `"concise"` / `"detailed"`），让模型只在需要 id 时才要详细版。在博客的 Slack 例子里，简洁版大约只用了详细版三分之一的 token。

### 错误：告诉模型如何恢复

把失败作为 `is_error` 结果返回，消息里点明问题和修法：

| 差 | 好 |
|---|---|
| `Error 400` | `Invalid date '2024-13-01': month must be 01–12. Use YYYY-MM-DD.` |
| `Not found` | `No customer with email 'ann@exmaple.com'. Did you mean 'ann@example.com'? Search by name with search_customers.` |
| `Traceback (most recent call last): ...` | `The weather service timed out. Retry once; if it fails again, tell the user the data is unavailable.` |

### 围绕任务做合并

把每个 API 端点都包成一个工具，会把编排工作推给模型，调用次数也会成倍增加。更好的做法是少量、按任务成形的工具：

| 按端点设计 | 按任务设计 |
|---|---|
| `list_users`、`list_events`、`create_event` | `schedule_event`（先找空闲时间，再预订） |
| `read_logs`（全部日志） | `search_logs(query, since)`，返回匹配行及上下文 |
| `create_pr`、`review_pr`、`merge_pr` | 一个带 `action` 枚举的 `pull_request` 工具 |

但也不要为了缩短列表而硬把不相关的操作合在一起——如果一个工具的描述需要写五遍"另外还能……"，就说明该拆了。如果两个工具都可能回答同一个请求，模型总会时不时选错：要么去掉重叠，要么在各自描述里写清什么时候该用另一个。

## 代码示例

同一个工具从差到好的改写：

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

[`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) 项目里的工具遵循同样的模式；例如它的天气工具在出错时会列出它知道的城市。

## 常见误区

::: warning "描述是写给人看的，模型会去读代码"
模型只能看到 `name`、`description` 和 `input_schema`。约束如果不在这里，对模型来说就不存在。
:::

::: warning "工具越多，Agent 越强"
每个工具都要占用上下文，也多了一个可能选错的选项。少量精心设计的任务级工具，通常胜过几十个薄薄的封装。
:::

::: warning "全部返回，模型自己会找到需要的"
过大的输出会挤占指令和之前的结果，抬高之后每次调用的成本，也更容易出错。要在源头过滤。
:::

::: warning "Demo 跑通了，工具设计就完成了"
工具质量要在大量多样化的任务中才能看出来。读对话记录、用评测衡量（见[评估 Agent](./evaluating-agents)）、持续改进——模型本身就是审阅自己工具描述的好帮手。
:::

## 讨论问题

- 挑一个你熟悉的内部 API。你会用哪三个任务级工具来代替它的端点？
- 什么时候应该返回一个需要模型回传的不透明 id，什么时候应该返回人类可读的名字？
- 只看日志，你怎么发现某个工具描述把模型搞糊涂了？

## 参考资料

- Anthropic, [Writing effective tools for agents — with agents](https://www.anthropic.com/engineering/writing-tools-for-agents), 2025
- Anthropic, [Define tools: best practices for tool definitions](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)
- Anthropic, [Handle tool calls: errors with is_error](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)（附录：为工具做提示词工程）
