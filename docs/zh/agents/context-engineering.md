# 上下文工程

> **一句话总结**：上下文工程（Context Engineering）就是在每次调用模型时，决定放进哪些 token：指令、工具定义、示例、检索数据、工具结果、历史记录。上下文是一份有限的*注意力预算*，输入越长，模型越不可靠（即**上下文腐化**），所以目标是用最少的高信号 token 把事情做成。数据应该通过工具*按需加载*，而不是一股脑预先塞进去。

## 背景与动机

提示词工程（Prompt Engineering）关注的是把一条指令写好。Agent 改变了问题的形态：它的输入在每一步都要从多个来源重新拼装——系统提示词、十几个工具 schema、不断增长的历史、文件内容、搜索结果。这些 token 大多不是你写的，而是工具带进来的。在一次长时间运行中，你*不*放进去的东西，和你放进去的东西同样重要。

Anthropic 的工程文章 [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)（2025 年 9 月）把上下文工程视为提示词工程的自然延续，把这项工作描述为：在推理过程中筛选并维护最合适的一组 token。本文逐一介绍上下文的各个组成部分和主要技巧。

## 核心概念

### 上下文是一份注意力预算

更大的上下文窗口并不意味着上下文不要钱。有两方面的证据：

- **迷失在中间（Lost in the Middle）**（[Liu et al., 2023, arXiv:2307.03172](https://arxiv.org/abs/2307.03172)）：在多文档问答和键值检索任务中，相关信息位于输入开头或结尾时，表现往往最好；位于中间时，表现明显下降。即使是专门为长上下文设计的模型也是如此。
- **上下文腐化（Context Rot）**（[Chroma 技术报告, 2025](https://www.trychroma.com/research/context-rot)）：在测试的 18 个模型上，随着输入变长，表现都变得不那么可靠，即使是简单任务。干扰信息的存在、信息的呈现方式都有影响，而不只是"信息在不在里面"。

Anthropic 的文章也用 *context rot* 来描述这一现象，并把上下文看作一种回报递减的有限资源：每个 token 都在消耗模型的注意力。在实践中，一个聚焦的 1 万 token 上下文，常常胜过一个包含同样答案、外加大量噪声的 10 万 token 上下文。

### 上下文的组成部分

```mermaid
flowchart LR
    SP[系统提示词] --> CW((上下文))
    TD[工具定义] --> CW
    EX[示例] --> CW
    RD[检索数据] --> CW
    TR[工具结果] --> CW
    HI[历史] --> CW
    CW --> M[模型调用]
```

| 部分 | 好的做法 | 常见问题 |
|---|---|---|
| **系统提示词** | 找准"合适的高度（Right Altitude）"：具体到足以引导行为，又笼统到给判断留有余地；分好段落（角色、工作方式、输出格式） | 为每种情况写死板的 if-else 规则，*或者*只有一句含糊的话 |
| **工具定义** | 数量少、彼此区分清楚、名称和描述明确；返回结果节省 token（见[工具设计](./tool-design)） | 大量功能重叠的工具，模型分不清该用哪个 |
| **示例** | 少量多样、有代表性的示例 | 把一长串边界情况塞进提示词 |
| **检索数据** | 只放这一步需要的内容，并标注来源 | "以防万一"塞进整篇文档 |
| **工具结果** | 简洁、结构化、可分页、错误信息有用 | 原样返回 50 KB 的 JSON |
| **历史** | 最近几轮原样保留，更早的轮次压缩 | 什么都永远保留 |

"合适的高度"这个说法和关于示例的建议都来自 Anthropic 的文章，其余是业界普遍认可的做法。

### 按需检索 vs 预先加载

把知识放进上下文，大体有两种策略：

- **预先加载（Preloading）**：一开始就检索所有可能相关的内容（经典 RAG），放进提示词。
- **按需检索（Just-in-time Retrieval）**：给 Agent 一些轻量的*引用*（文件路径、URL、查询工具），由它在认为需要时通过工具加载数据。

| | 预先加载 | 按需检索 |
|---|---|---|
| 延迟 | 一次检索，之后每步都快 | 运行中多出一些工具调用 |
| Token 消耗 | 高，而且很多可能用不上 | 只消耗真正需要的部分 |
| 时效性 | 开始时的快照 | 读取当前数据 |
| 故障模式 | 噪声、上下文腐化 | Agent 不知道该找什么 |
| 适用于 | 小而稳定、总是相关的上下文 | 大型语料、代码库、探索性任务 |

Anthropic 的文章把 Claude Code 描述为一种**混合**方式：一部分上下文（比如项目说明文件）预先加载，其余的在需要时通过文件搜索等工具去探索。混合通常就是答案：小而总是需要的内容预先加载，其他一切通过工具暴露。

### 哪些东西该拿掉

决定*不*发送什么，是这门手艺的核心。可以考虑移除的内容：

- **过时的工具结果**：Agent 读完一个文件并据此行动之后，原始内容往往可以拿掉，需要时再读一遍成本很低。项目里的压缩器就是先清除旧的工具结果，再考虑总结。
- **重复的指令**：同一条规则在不同地方说了三遍。
- **用不上的工具**：工具定义在每次调用中都占 token，还会增加决策噪声。可以按任务加载工具集，或按需加载工具（见 [Skills](./skills)、[MCP](./mcp)）。
- **簿记信息**：计数器、内部 ID、调试信息。把它们留在状态里，不要放进上下文。
- **不需要的不可信文本**：你放进来的每个网页或邮件，同时也是[提示词注入](./security)的攻击面。

### 面向长任务的上下文工程

当任务超出一个上下文窗口时，Anthropic 的文章列出了三种技巧：

1. **压缩（Compaction）**：总结历史，然后带着摘要继续（见[上下文压缩](./context-compaction)）。
2. **结构化笔记**：Agent 在上下文之外写笔记，之后再读回（见[上下文、状态与记忆](./context-state-memory)）。
3. **子 Agent 架构**：把聚焦的子任务交给拥有干净上下文的子 Agent，由它们返回浓缩的结果（见[子 Agent](./subagents)）。

### 稳定前缀与缓存

上下文的排布也会影响成本。提示词缓存通常基于输入中完全相同的*前缀*生效。所以要把稳定的部分（系统提示词、工具定义）放在前面，变化的部分放在后面，并避免每一轮都改写系统提示词。把实时待办列表注入系统提示词虽然方便，但每次更新都会破坏缓存前缀。项目里的做法是：让待办列表通过工具结果返回，并在压缩摘要中固定保留。

## 代码示例

有意识地拼装上下文，从稳定到易变排列，并明确选择放进哪些内容：

```python
def build_request(task, history, tools, retriever=None):
    system = SYSTEM_PROMPT                                  # stable: cached prefix
    tool_specs = [t.spec() for t in tools.for_task(task)]   # only tools this task needs
    messages = [{"role": "user", "content": task}]
    if retriever:                                           # small, always-relevant preload
        docs = retriever.top_k(task, k=3)
        messages[0]["content"] += "\n\n" + "\n\n".join(
            f"<doc source='{d.source}'>{d.text[:2000]}</doc>" for d in docs)
    messages += history                                     # already compacted upstream
    return {"system": system, "tools": tool_specs, "messages": messages}
```

项目 `agent.py` 中的 `SYSTEM_PROMPT` 和 `tools.py` 中的工具描述，是"合适的高度"的小例子，见 [`03-react-agent`](/zh/projects/03-react-agent)。

## 常见误区

::: warning "有了 100 万 token 的窗口，就不用做取舍了"
容量不等于注意力。又长又嘈杂的上下文会降低可靠性，而且每次调用都更贵。把空间留给相关的内容，而不是所有内容。
:::

::: warning "指令越多，Agent 越可靠"
超过某个程度后，多出来的规则会互相冲突、被忽略，或者把任务本身挤到一边。更好的做法是一份清晰、结构良好的提示词，加上好用的工具和示例。
:::

::: warning "上下文工程就是一次性设计好提示词"
上下文每一步都在变化。大部分工作在于各种策略：工具结果长什么样、何时清除或总结、检索什么以及何时检索。
:::

## 讨论问题

- 找一个你用过的 Agent：第 20 步时，它的上下文中还有多大比例是有用的？你会如何衡量？
- 什么情况下你会选择预先加载文档，而不是让 Agent 自己去搜索？
- 你的 Agent 有 40 个工具。有哪三种办法可以减少模型每次调用看到的内容？
- 如何检验对系统提示词的一次修改是让 Agent 变得更好，还是仅仅变得不同？（见[评估驱动开发](./eval-driven-development)）

## 参考资料

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025
- Liu et al., [Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172), 2023（TACL）
- Hong, Troynikov, Huber, [Context Rot: How Increasing Input Tokens Impacts LLM Performance](https://www.trychroma.com/research/context-rot), Chroma, 2025
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
