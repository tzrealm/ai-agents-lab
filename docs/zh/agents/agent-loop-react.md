# Agent 循环与 ReAct

> **一句话总结**：Agent 就是一个循环：模型推理下一步该做什么，调用工具，观察结果，如此往复，直到能给出答案。ReAct（Yao et al., 2022）为这种"推理与行动交替"的模式命了名。循环本身很简单，工程难点在于**何时停止**：给出最终答案、步数/时间/成本预算、循环检测，以及妥善处理被截断或被拒绝的回复。

## 背景与动机

[什么是 Agent](./what-is-an-agent) 用几行代码介绍了这个循环，但这几行代码掩盖了实践中大部分会出问题的地方。没有步数上限的 Agent 可能把同一个搜索调用 40 次；没有成本预算的 Agent 每一轮都会重新发送越来越长的上下文；忽略截断回复的 Agent 可能执行一个只生成了一半的工具调用；而遇到第一个工具错误就崩溃的 Agent，根本没有机会自我恢复。

这篇文章把循环当作一段由你负责的软件来审视：这个模式从哪里来、由哪些部分组成、一个最小可用的生产级循环需要哪些停止条件。配套项目 [`03-react-agent`](/zh/projects/03-react-agent) 用大约 150 行 Python 实现了本文的全部内容。

## 核心概念

### ReAct：推理与行动交替进行

在 ReAct 之前，有两条基本各自独立的研究路线。**思维链（Chain-of-Thought）** 提示让模型一步步推理，但只能基于它已有的知识，因此会编造事实，并把错误一路带下去。**行动生成** 则让模型在环境中输出动作，却没有显式地推理"为什么这么做"。

ReAct 论文（[Yao et al., 2022, arXiv:2210.03629](https://arxiv.org/abs/2210.03629)，发表于 ICLR 2023）把两者结合起来：模型先写一段*思考（Thought）*，再给出一个*行动（Action）*，然后从环境获得一个*观察（Observation）*，循环往复。论文报告：在 HotpotQA 和 FEVER 上，通过一个简单的 Wikipedia API 与外界交互，减少了单纯思维链中出现的幻觉和错误传播；在 ALFWorld 和 WebShop 这两个交互式基准上，仅用一两个示例做提示，ReAct 的成功率就比模仿学习和强化学习基线分别高出 34 和 10 个百分点（绝对值）。作者还强调，这样产生的轨迹更容易被人阅读和调试。

```mermaid
flowchart LR
    T["思考<br/>下一步做什么"] --> A["行动<br/>调用工具"]
    A --> O["观察<br/>工具结果"]
    O --> T
    T -->|达成目标| F[最终回答]
    T -->|预算耗尽| S[停止]
```

### 原生工具调用 vs 文本解析式 ReAct

最初的 ReAct 提示要求模型按固定格式输出纯文本，再由 harness 用正则表达式解析：

```text
Thought: I need the hotel price.
Action: read_file
Action Input: {"path": "notes/hotel.md"}
```

现代模型 API 直接支持工具调用（Tool Calling）：你发送工具定义（名称、描述、JSON schema），模型返回结构化的 `tool_use` 块，包含名称、id 和已解析好的参数；你再返回引用这些 id 的 `tool_result` 块。具体机制见[工具调用](./tool-calling)。

| | 文本解析式 ReAct | 原生工具调用 |
|---|---|---|
| 行动格式 | 需要自己解析的自由文本 | 带 JSON 参数的结构化块 |
| 典型故障 | 标签写错、JSON 不合法、夹杂多余文字、模型自己编出 "Observation:" 行 | 参数不符合 schema（更少见，也容易校验） |
| 并行调用 | 别扭 | 一轮里可以有多个 `tool_use` 块 |
| 推理过程 | 显式的 `Thought:` 行 | 工具调用前的文本块，或模型内置的推理 |
| 适用场景 | 不支持工具的模型，或教学 | 几乎所有情况 |

ReAct 的*思想*（思考、行动、观察）原封不动地保留了下来，变的只是传输格式。项目里附带了一个小小的文本解析器（`react_text.py`），专门用来展示旧格式有多脆弱。

### 一次迭代的结构

原生工具调用循环的每一轮都做同样的五件事：

1. **检查预算**，然后才开始花钱。
2. **调用模型**，传入系统提示词、工具定义和历史记录。
3. **原样追加助手回复**到历史中，包括其中的工具调用。
4. **根据停止原因分支**：最终回答就结束循环，有工具调用就执行。
5. **执行所有被请求的工具**，并把*全部*结果放进**一条** user 消息发回，每个结果都带上对应的 `tool_use_id` 和错误标记。

第 5 步比看起来更重要。工具错误会变成模型能读懂、能应对的 `is_error` 结果（"文件不存在，请用 list_files 查看"），而不是让整个运行终止的异常。从错误中恢复，正是 Agent 有用的很大一部分原因。

### 停止条件

一个循环需要不止一种结束方式：有的是成功，有的是保护性的，有的是 API 发来的信号。

| 停止条件 | 类型 | 应对方式 |
|---|---|---|
| 模型返回文本且没有工具调用（`end_turn`） | 成功 | 返回答案 |
| 达到步数预算 | 保护 | 停止，并报告已完成的部分 |
| 达到时间预算 | 保护 | 停止；长时间运行的工具需要自己的超时 |
| 达到 token / 成本预算 | 保护 | 在下一次调用*之前*停止，而不是之后 |
| 同一调用重复 N 次 | 保护 | 先警告模型，再停止 |
| 输出被截断（`max_tokens`） | API 信号 | 不要执行可能不完整的工具调用；停止或给更多空间重试 |
| 模型拒绝（`refusal`） | API 信号 | 如实上报，不要盲目重试 |
| 无法恢复的工具或基础设施错误 | 失败 | 带着明确的状态停止（见[容错](./fault-tolerance)） |

除了答案，还要返回一个**状态**（`done`、`max_steps`、`loop_detected`……）。调用方、评估和监控面板都需要区分"完成了"和"放弃了"。

### 预算：步数、时间与成本

预算把一个开放式循环变成有界的循环，也能缓解[错误累积](./why-demos-break)问题：运行得越久，跑偏的机会就越多。

- **步数**（模型调用次数）是最简单的旋钮。根据实际运行来定：如果成功的运行一般需要 5–8 步，那么 15–20 的上限既能拦住失控的运行，又不会误伤正常工作。
- **时间**对交互式场景很重要。每次调用前检查时钟；测试中注入假时钟，保证结果确定。
- **Token / 成本**比步数增长得更快，因为每次调用都要重新发送完整历史。用 API 返回的 usage 字段累计 `input_tokens + output_tokens`。让单次调用成本不至于无限增长的，是[上下文压缩](./context-compaction)。

### 循环检测

模型有时会卡住：反复读同一个文件，反复执行同一个失败的搜索。最简单的检测方法是统计完全相同的调用（工具名相同、规范化后的参数相同）。双阈值策略很好用：到达第一个阈值时，*不执行*这次调用，而是返回一个错误结果，告诉模型它在重复自己——很多模型被提醒后就会换个思路；到达第二个阈值时，停止运行。

统计相同调用抓不住更隐蔽的循环，比如在两个调用之间来回切换，或者无休止地翻页。生产级 harness 会加上"K 步内没有新信息"之类的启发式规则，但不存在完美的检测器，预算才是最后的兜底。

## 代码示例

一个精简版的循环。项目中的 `agent.py` 在此基础上增加了时间和 token 预算、追踪记录和上下文压缩。

```python
def run(task, llm, tools, max_steps=12):
    messages = [{"role": "user", "content": task}]
    seen = Counter()
    for step in range(max_steps):
        response = llm.complete(SYSTEM, messages, tools.specs())
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason in ("refusal", "max_tokens"):
            return response.stop_reason, response.text
        if not response.tool_calls:                      # end_turn: final answer
            return "done", response.text
        results = []
        for call in response.tool_calls:
            key = (call.name, json.dumps(call.input, sort_keys=True))
            seen[key] += 1
            if seen[key] >= 3:
                content, is_error = "You already tried this exact call. Try something else.", True
            else:
                content, is_error = tools.execute(call.name, call.input)
            results.append({"type": "tool_result", "tool_use_id": call.id,
                            "content": content, "is_error": is_error})
        messages.append({"role": "user", "content": results})  # ALL results, ONE message
    return "max_steps", "Stopped: step budget exhausted."
```

完整实现见项目讲解：[`03-react-agent`](/zh/projects/03-react-agent)。

## 常见误区

::: warning "ReAct 是一个框架或库"
ReAct 是一篇论文提出的提示与控制模式。任何让模型思考、行动、观察的工具调用循环都在做 ReAct，与用什么库无关。
:::

::: warning "步数上限就是停止条件"
步数上限只是安全网，正常的退出方式是模型判断自己已经完成。如果大多数运行都是撞到上限才结束，说明别处出了问题：工具不清晰、上下文缺失，或者任务本身无法完成。
:::

::: warning "工具出错就该抛异常"
异常会终结整个运行，而错误*结果*能让模型读到哪里出了问题并重试。异常应该只留给 harness 自身的故障。
:::

::: warning "调用之后再检查预算"
那时钱已经花出去了。应该在每次调用模型之前检查，确保最后一次调用是你负担得起的。
:::

## 讨论问题

- 你的 Agent 成功运行一般需要 4–9 步。你会设多大的步数上限？之后如何调整？
- 如何检测一个在两个不同调用之间来回切换、却毫无进展的 Agent？
- 当模型输出在工具调用中途被 `max_tokens` 截断时，是停止更好，还是提高上限重试更好？两种做法各可能出什么问题？
- 最终状态应该携带哪些信息，才能让[评估](./evaluating-agents)为这次运行打分？

## 参考资料

- Yao et al., [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629), 2022（ICLR 2023）
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic 文档，[Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
