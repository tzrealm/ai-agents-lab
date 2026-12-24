# Agent 循环与 ReAct

> **一句话总结**：Agent 就是一个循环：模型先想下一步该做什么，再调用工具、观察结果，这样反复进行，直到能给出答案。这种"推理与行动交替"的模式叫 ReAct，名字来自 Yao et al., 2022。循环本身很简单，难的是**什么时候停**：给出最终答案、步数/时间/成本预算用完、检测到原地打转，以及妥善处理输出被截断或模型拒绝回答的情况。

## 背景与动机

[什么是 Agent](./what-is-an-agent) 用几行代码介绍了这个循环，但实践中容易出问题的地方，大多没有在这几行代码里体现出来。没有步数上限，Agent 可能把同一个搜索调用 40 次；没有成本预算，Agent 可能每一轮都在为很长的上下文花钱；不处理输出截断，Agent 可能执行一个只生成了一半的工具调用；一遇到工具错误就崩溃，Agent 就根本没有机会补救。

这篇文章把循环看作一段由你自己维护的代码，来回答几个问题：这个模式从哪里来？由哪些部分组成？一个最简单的生产级循环需要哪些停止条件？配套项目 [`03-react-agent`](/zh/projects/03-react-agent) 用大约 150 行 Python 实现了本文的全部内容。

## 核心概念

### ReAct：推理与行动交替进行

在 ReAct 之前，有两条研究路线，基本上各走各的。**思维链（Chain-of-Thought）** 提示让模型一步步推理，但模型只能用自己已有的知识，所以可能编造事实，还会把错误一路带下去。**行动生成** 则让模型在环境中输出动作，但不要求它说清楚"为什么这么做"。

ReAct 论文（[Yao et al., 2022, arXiv:2210.03629](https://arxiv.org/abs/2210.03629)，发表于 ICLR 2023）把两者结合起来：模型先写一段*思考（Thought）*，再给出一个*行动（Action）*，然后从环境得到一个*观察（Observation）*，如此循环。论文报告：在 HotpotQA 和 FEVER 上，让模型调用一个简单的 Wikipedia API，就能减少只用思维链时出现的幻觉和错误传播；在 ALFWorld 和 WebShop 这两个交互式基准测试上，提示词里只给一两个示例，ReAct 的成功率就比模仿学习和强化学习的基线方法分别高出 34 和 10 个百分点（绝对值）。作者还强调，这样产生的执行轨迹更方便人阅读和调试。

```mermaid
flowchart LR
    T["思考<br/>下一步做什么"] --> A["行动<br/>调用工具"]
    A --> O["观察<br/>工具结果"]
    O --> T
    T -->|达成目标| F[最终回答]
    T -->|预算耗尽| S[停止]
```

### 原生工具调用 vs 文本解析式 ReAct

最初的 ReAct 提示要求模型按固定格式输出纯文本，再由 Harness（运行时框架）用正则表达式解析：

```text
Thought: I need the hotel price.
Action: read_file
Action Input: {"path": "notes/hotel.md"}
```

现代模型 API 直接支持工具调用（Tool Calling）：你发送工具定义（名称、描述、JSON schema），模型返回结构化的 `tool_use` 块，包含名称、id 和解析好的参数；你再返回 `tool_result` 块，用 id 标明对应哪次调用。具体机制见[工具调用](./tool-calling)。

| | 文本解析式 ReAct | 原生工具调用 |
|---|---|---|
| 行动格式 | 需要自己解析的自由文本 | 带 JSON 参数的结构化块 |
| 典型故障 | 标签写错、JSON 不合法、夹杂多余文字、模型自己编出 "Observation:" 行 | 参数不符合 schema（更少见，也容易校验） |
| 并行调用 | 不好实现 | 一轮里可以有多个 `tool_use` 块 |
| 推理过程 | 直接写在 `Thought:` 行里 | 工具调用前的文本块，或模型内置的推理 |
| 适用场景 | 不支持工具的模型，或教学 | 几乎所有情况 |

ReAct 的*思路*（思考、行动、观察）完整保留了下来，变的只是传输格式。项目里附带了一个小型文本解析器（`react_text.py`），专门用来展示旧格式有多容易出错。

### 一轮循环做了什么

使用原生工具调用时，每一轮循环都做同样的五件事：

1. **先检查预算**，再花钱。
2. **调用模型**，传入系统提示词、工具定义和历史记录。
3. **把助手回复原样加到**历史记录里，包括其中的工具调用。
4. **根据停止原因决定下一步**：是最终回答就结束循环，有工具调用就执行。
5. **执行模型请求的所有工具**，把*全部*结果放进**一条** user 消息发回，每个结果都带上对应的 `tool_use_id` 和错误标记。

第 5 步比看起来更重要。工具出错时，应该返回一个 `is_error` 结果，让模型看懂并想办法处理（"文件不存在，请用 list_files 查看"），而不是抛出异常、让整个运行中断。Agent 之所以有用，很大程度上就是因为它能从错误中恢复。

### 停止条件

循环不能只有一种结束方式：有的代表成功，有的是为了保护系统，有的是 API 发来的信号。

| 停止条件 | 类型 | 应对方式 |
|---|---|---|
| 模型返回文本且没有工具调用（`end_turn`） | 成功 | 返回答案 |
| 达到步数预算 | 保护 | 停止，并报告已完成的部分 |
| 达到时间预算 | 保护 | 停止；耗时较长的工具需要单独设置超时 |
| 达到 token / 成本预算 | 保护 | 在下一次调用*之前*停止，而不是之后 |
| 同一调用重复 N 次 | 保护 | 先提醒模型，再停止 |
| 输出被截断（`max_tokens`） | API 信号 | 不要执行可能不完整的工具调用；停止，或调高上限后重试 |
| 模型拒绝（`refusal`） | API 信号 | 如实告诉调用方，不要不加判断地重试 |
| 无法恢复的工具或基础设施错误 | 失败 | 停止，并返回明确的状态（见[容错](./fault-tolerance)） |

除了答案，还要返回一个**状态**（`done`、`max_steps`、`loop_detected`……）。调用方、评估和监控面板都需要区分"完成了"和"放弃了"。

### 预算：步数、时间与成本

有了预算，循环就不会无限制地跑下去。预算也能缓解[错误累积](./why-demos-break)问题：运行得越久，跑偏的机会就越多。

- **步数**（模型调用次数）是最容易设置的一项。根据实际运行情况来定：如果成功的运行一般需要 5–8 步，那么把上限设为 15–20，既能拦住失控的运行，又不会打断正常的任务。
- **时间**对交互式场景很重要。每次调用前都看一下已经用了多久；测试时换成假时钟，保证每次结果一样。
- **Token / 成本**比步数增长得更快，因为每次调用都要重新发送完整历史。可以用 API 返回的 usage 字段累计 `input_tokens + output_tokens`。要让单次调用的成本不无限增长，就得靠[上下文压缩](./context-compaction)。

### 循环检测

模型有时会卡住：反复读同一个文件，反复执行同一个失败的搜索。最简单的检测方法是统计完全相同的调用（工具名相同、规范化后的参数相同）。设两个阈值的做法很好用：到达第一个阈值时，*不执行*这次调用，而是返回一个错误结果，告诉模型它在重复同样的操作，很多模型得到提醒后就会换个思路；到达第二个阈值时，停止运行。

只统计相同调用，发现不了更隐蔽的循环，比如在两个调用之间来回切换，或者没完没了地翻页。生产级 Harness 会加上"K 步内没有新信息"之类的经验规则，但没有哪种检测方法是完美的，预算才是最后一道防线。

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
ReAct 是一篇论文提出的模式，讲的是怎么写提示词、怎么控制流程。只要工具调用循环让模型思考、行动、观察，就是在用 ReAct，跟用什么库无关。
:::

::: warning "步数上限就是停止条件"
步数上限只是一道保险，正常的结束方式是模型判断自己已经完成。如果大多数运行都是到了上限才结束，说明别的地方出了问题：工具说明不清楚、缺少上下文，或者任务本身就无法完成。
:::

::: warning "工具出错就该抛异常"
异常会中断整个运行，而错误*结果*能让模型知道哪里出了问题，然后重试。只有 Harness 自身出故障时，才应该抛异常。
:::

::: warning "调用之后再检查预算"
那时钱已经花出去了。应该在每次调用模型之前检查，确保最后一次调用也没有超出预算。
:::

## 讨论问题

- 你的 Agent 成功运行一般需要 4–9 步。你会设多大的步数上限？之后如何调整？
- 如何检测一个在两个不同调用之间来回切换、却毫无进展的 Agent？
- 如果工具调用刚生成到一半，输出就因为 `max_tokens` 被截断，是停止更好，还是提高上限重试更好？两种做法各可能出什么问题？
- 最终状态里应该包含哪些信息，才能让[评估](./evaluating-agents)给这次运行打分？

## 参考资料

- Yao et al., [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629), 2022（ICLR 2023）
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic 文档，[Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
