# 什么是 Agent

> **一句话总结**：Agent 是由大模型主导流程的系统：模型在循环中调用工具，根据环境的反馈自己决定下一步，直到完成目标或触发停止条件（如步数上限）。判断是不是 Agent，关键不看用了什么工具或框架，而是看**流程是不是由模型掌控**。

## 背景与动机

普通的 LLM 调用是一次性的：输入文本，输出文本。它没法核实事实、运行代码，也发现不了自己第一次答错了。而很多真实任务，比如修一个 bug、调研一个问题、处理一张客服工单，都需要好几步，而且要走几步、按什么顺序走，事先没法确定。Agent 就是用来处理这类开放式任务的。

## 核心概念

### 一个实用的定义

Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 是这样定义 Agent 的：在这类系统里，LLM **动态决定自己的流程和工具用法**，任务怎么完成由它自己掌控。实际做出来的 Agent，通常就是：

> 一个大模型，在循环中使用工具，并根据环境的反馈行动。

Simon Willison 给出了[更简短的说法](https://simonwillison.net/2025/Sep/18/agents/)：LLM Agent 就是*在循环中运行工具来实现目标*。"来实现目标"说明循环不会一直转下去：任务完成了就结束；触发了 Harness（运行时框架，也就是运行循环的那层代码）设定的停止条件，比如最大循环次数，也会结束。

### Agent 循环

```mermaid
flowchart LR
    G[目标] --> T[思考<br/>决定下一步]
    T --> A[行动<br/>调用工具]
    A --> O[观察<br/>读取结果]
    O --> T
    T -->|达成目标| D[完成]
```

每一轮，模型都会查看到目前为止的全部信息（目标、之前的行动、工具结果），然后二选一：再调用一个工具，或者停下来给出答案。这种边推理边行动的模式，是由 ReAct 论文（[Yao et al., 2022](https://arxiv.org/abs/2210.03629)）推广开的。

### 不是“是不是 Agent”，而是“模型做主到什么程度”

“普通 LLM 应用”和“Agent”之间没有一条清晰的分界线。更有用的问题是：**整个流程里，有多少由模型决定，有多少由你的代码决定？** 下表从上往下，模型做主的部分越来越多：

| 层级 | 模型决定什么 | 例子 |
|---|---|---|
| 单次 LLM 调用 | 只决定回答的内容 | 总结这封邮件 |
| LLM + 一次工具调用 | 要不要调用工具、用什么参数 | "巴黎天气怎么样？" → 天气 API |
| 工作流（Workflow） | 每一步的内容；有哪些步骤由**你的代码**定死 | 起草 → 翻译 → 校对的流水线 |
| Agent | **走哪些步骤、按什么顺序、何时停止** | "找到并修复失败的测试" |

可以把它想成一个旋钮，调节的是模型做主的程度，也就是自主程度（autonomy）。只有任务需要时才调高，见[工作流与 Agent 的区别](./workflow-vs-agent)。

### 目前 Agent 擅长的场景

- **编程 Agent（Coding Agent）**：例如 Claude Code、OpenAI Codex CLI。环境能快速给出客观的反馈：代码能不能编译、测试过没过。
- **研究型 Agent**：搜索、阅读、沿着线索继续查，最后汇总成结论。
- **运维与客服**：跨多个系统排查问题，然后执行影响范围有限的操作。

它们的共同点是：事先不知道具体要怎么走，但能清楚地看出有没有进展。

## 代码示例

整个思路几行代码就能写出来。下面的 `llm` 和 `tools` 只是占位符，阶段 2 会实现真正能用的版本。

```python
def run_agent(goal, llm, tools, max_steps=10):
    messages = [{"role": "user", "content": goal}]
    for _ in range(max_steps):
        reply = llm(messages, tools=tools)       # model decides the next step
        messages.append(reply)
        if not reply.tool_calls:                 # no tool requested -> done
            return reply.text
        for call in reply.tool_calls:            # act, then observe
            result = tools[call.name](**call.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    raise RuntimeError("Step limit reached without finishing")
```

可以看到，循环本身非常简单。真正难的部分都在循环之外：`messages` 里放什么、工具怎么设计、什么时候停止、允许 Agent 做什么。学习路线后面的阶段讲的就是这些。

## 常见误区

::: warning "Agent 就是一个框架"
LangGraph、CrewAI 等只是用来*构建* Agent 的工具。Agent 指的是那个循环，加上模型在其中做的决定，用纯 Python 就能写。
:::

::: warning "自主程度越高越好"
自主程度越高，结果越难预测，速度越慢，花费也越高。如果能事先把步骤写下来，工作流通常是更好的选择。
:::

::: warning "加了人设的聊天机器人就是 Agent"
只会回话的聊天机器人既不掌控流程，也不会对环境做任何操作。有工具，再加上由模型驱动的循环，才算 Agent。
:::

## 讨论问题

- 从你自己的工作里挑一个任务，它适合上表中的哪一行？为什么？
- 为什么编程 Agent 比订机票之类的 Agent 效果更好？
- 在代码示例中，如果去掉 `max_steps`，可能会出什么问题？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Simon Willison, [I think "agent" may finally have a widely enough agreed upon definition to be useful jargon now](https://simonwillison.net/2025/Sep/18/agents/), 2025
- Yao et al., *ReAct: Synergizing Reasoning and Acting in Language Models*, 2022. [arXiv:2210.03629](https://arxiv.org/abs/2210.03629)
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023
- Zero2Agent，[什么是 Agent](https://onefly.top/zero2Agent/learn-agent-basic/01-what-is-an-agent/index.html)
