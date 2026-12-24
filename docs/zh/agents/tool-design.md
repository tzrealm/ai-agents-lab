# 写出模型好用的工具

> **一句话总结**：工具定义就是一段**提示词**，而且只有模型会读它。好工具的名字清楚、没有歧义；描述像写给新同事的文档；Schema 限制得很严（枚举、必填字段）；输出只包含下一步需要的信息，不浪费 token；错误信息能告诉模型怎么改。要围绕任务设计少量工具，而不是每个 API 端点都做一个工具。

## 背景与动机

Agent 选错了工具，参数格式传错了，或者一次收到 40 KB 的返回结果、抓不住重点，这时人的第一反应往往是怪模型。但问题通常出在工具上。模型读不到你的代码，没法问你问题，也看不了 API 文档。它只能根据 `name`、`description` 和 `input_schema` 做决定，再根据你返回的文本继续推理。

Anthropic 的文档说，详细的描述是"影响工具效果的最重要因素，远超其他因素"（[定义工具](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)），其工程博客 [Writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents) 也提到，只是小幅修改工具描述，评估结果就有了大幅提升。所以要把工具定义当作和代码放在一起的提示词来对待：要评审、要测试，还要不断改进。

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

每个阶段都有各自的改进办法。下表列出了常见症状和对应的改法。

| 对话记录里的症状 | 可能原因 | 改法 |
|---|---|---|
| 调错工具，或根本不调 | 名字/描述有重叠或太含糊 | 改名，写明"什么时候用 / 什么时候别用" |
| 自己编参数格式 | 参数只写成字符串，没限定类型，也没有示例 | 枚举、`format`、带例子的描述、`input_examples` |
| 反复调用同一个工具 | 错误只说"失败"，没有提示 | 在错误信息里写明该怎么改 |
| 上下文很快被撑满 | 工具把整条记录全部返回 | 过滤、分页、截断、`response_format` |
| 一个任务调用很多次 | 一个端点一个工具 | 合并成任务级工具 |

### 名字：没有歧义、带命名空间

- 用模型自然会想到的动词和名词：`search_orders`，而不是 `query_v2`。
- 工具来自多个服务时，用前缀区分（也就是命名空间，namespacing）：`github_list_prs`、`slack_send_message`。工具变多，或者工具是按需加载时，这一点更重要。工程博客提到，服务名放在前面还是后面，对不同模型的效果可能不同，要实际测试。
- 参数名同样重要：`user_id` 比 `user` 好；`start_date` 比 `from` 好。

### 描述就是文档

写描述时，要像给新入职的同事讲解一样。Anthropic 建议每个工具至少写 3–4 句话，说明：

1. 它做什么、返回什么。
2. 什么时候用，以及什么时候**不该**用。
3. 每个参数是什么意思，会怎样影响工具的行为。
4. 注意事项和限制（数据范围、单位、调用频率限制、*不*返回哪些信息）。

### Schema：用类型把要求说清楚

- 真正必填的字段标为 `required`；可选字段给出合理的默认值，并在描述里写明。
- 取值固定的字段用 `enum`（`"unit": {"enum": ["celsius", "fahrenheit"]}`），不要指望模型猜对拼写。
- 明确写出格式（`"format": "date"`、"ISO 8601"、"金额以分为单位"）。
- 参数复杂或有嵌套时，添加 `input_examples`，也就是符合 Schema 的示例输入。每个示例都会消耗输入 token，所以只给确实需要的工具加。
- 如果参数格式出错的代价很高，就开启 `strict: true`（见[工具调用](./tool-calling)）。

### 输出：信息有用、少占 token

工具输出会进入上下文窗口，之后每次调用都一直占着位置。所以只返回下一步需要的内容：

- 优先返回有意义的字段（`name`、`status`、`url`），而不是只有系统内部才看得懂的字段（`uuid`、`mime_type`），除非后面的调用确实要用这个 id。
- 做好分页、过滤和截断，并设置合理的默认值。结果被截断时要明说，并建议模型缩小查询范围。工程博客提到，Claude Code 默认把单次工具响应限制在 25,000 token 以内。
- 可以考虑加一个 `response_format` 参数（例如 `"concise"` / `"detailed"`），让模型只在需要 id 时才请求详细版。在博客的 Slack 例子里，简洁版用的 token 大约只有详细版的三分之一。

### 错误：告诉模型怎么补救

工具失败时，返回带 `is_error` 的结果，并在消息里说清楚问题出在哪、该怎么改：

| 差 | 好 |
|---|---|
| `Error 400` | `Invalid date '2024-13-01': month must be 01–12. Use YYYY-MM-DD.` |
| `Not found` | `No customer with email 'ann@exmaple.com'. Did you mean 'ann@example.com'? Search by name with search_customers.` |
| `Traceback (most recent call last): ...` | `The weather service timed out. Retry once; if it fails again, tell the user the data is unavailable.` |

### 围绕任务合并工具

如果把每个 API 端点都包成一个工具，先调哪个、后调哪个就全要靠模型来安排，调用次数也会成倍增加。更好的做法是按任务来设计，工具少而精：

| 按端点设计 | 按任务设计 |
|---|---|
| `list_users`、`list_events`、`create_event` | `schedule_event`（先找空闲时间，再预订） |
| `read_logs`（全部日志） | `search_logs(query, since)`，返回匹配的行和前后几行 |
| `create_pr`、`review_pr`、`merge_pr` | 一个带 `action` 枚举的 `pull_request` 工具 |

但也不要为了减少工具数量，硬把不相关的操作合在一起。如果一个工具的描述里要写五遍"另外还能……"，就说明该拆了。如果两个工具看起来都能处理同一个请求，模型有时就会选错：要么去掉重叠，要么在各自的描述里写清楚什么时候该用另一个。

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

[`02-tool-calling-loop`](/zh/projects/02-tool-calling-loop) 项目里的工具也是这样写的。例如天气工具出错时，会列出它支持的城市。

## 常见误区

::: warning "描述是写给人看的，模型会去读代码"
模型只能看到 `name`、`description` 和 `input_schema`。如果某个限制没写在这里，对模型来说就等于不存在。
:::

::: warning "工具越多，Agent 越强"
每个工具都要占用上下文，也多了一个可能选错的选项。几个精心设计的任务级工具，通常比几十个简单包一层 API 的工具更好用。
:::

::: warning "全部返回，模型自己会找到需要的"
输出太长，会挤占指令和之前结果的空间，让之后每次调用都更贵，也更容易出错。应该在工具返回之前就过滤好。
:::

::: warning "Demo 跑通了，工具设计就完成了"
工具好不好用，要在大量不同的任务中才能看出来。要多看对话记录，用评估来衡量（见[评估 Agent](./evaluating-agents)），再持续改进。模型本身就很适合帮你审阅工具描述。
:::

## 讨论问题

- 挑一个你熟悉的内部 API。你会用哪三个任务级工具来代替它的端点？
- 什么时候应该返回一个看不出含义、但需要模型回传的 id，什么时候应该返回人能看懂的名字？
- 只看日志，你怎么发现某个工具描述把模型搞糊涂了？

## 参考资料

- Anthropic, [Writing effective tools for agents — with agents](https://www.anthropic.com/engineering/writing-tools-for-agents), 2025
- Anthropic, [Define tools: best practices for tool definitions](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools)
- Anthropic, [Handle tool calls: errors with is_error](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)（附录：为工具做提示词工程）
