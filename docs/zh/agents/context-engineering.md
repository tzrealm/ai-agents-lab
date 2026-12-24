# 上下文工程

> **一句话总结**：上下文工程（Context Engineering）就是在每次调用模型时，决定把哪些 token 放进去：指令、工具定义、示例、检索数据、工具结果、历史记录。上下文是一份有限的*注意力预算*，输入越长，模型越不可靠（即**上下文退化**），所以目标是只放最有用的信息，用尽量少的 token 把事情做成。数据应该通过工具*按需加载*，而不是提前全部塞进去。

## 背景与动机

提示词工程（Prompt Engineering）关注的是把一条指令写好。到了 Agent 这里，问题变了：每一步的输入都要重新拼装，来源也很多，有系统提示词、十几个工具 schema、不断增长的历史、文件内容和搜索结果。这些 token 大多不是你写的，而是工具带进来的。运行时间一长，*不*放什么和放什么同样重要。

Anthropic 的工程文章 [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)（2025 年 9 月）认为，上下文工程是提示词工程自然发展的下一步，要做的是在推理过程中挑选并维护最合适的一组 token。本文逐一介绍上下文的各个组成部分和主要技巧。

## 核心概念

### 上下文是一份注意力预算

窗口变大了，也不等于可以随便往里放东西。有两方面的证据：

- **迷失在中间（Lost in the Middle）**（[Liu et al., 2023, arXiv:2307.03172](https://arxiv.org/abs/2307.03172)）：在多文档问答和键值检索任务中，相关信息放在输入的开头或结尾时，模型表现往往最好；放在中间时，表现明显下降。即使是专门为长上下文设计的模型也是如此。
- **上下文退化（Context Rot）**（[Chroma 技术报告, 2025](https://www.trychroma.com/research/context-rot)）：测试了 18 个模型，输入越长，表现越不可靠，简单任务也不例外。影响结果的不只是"信息在不在里面"，还有干扰信息和信息的呈现方式。

Anthropic 的文章也用 *context rot* 来描述这一现象，并把上下文看作一种有限的资源，放得越多，新增内容带来的好处越小，因为每个 token 都在消耗模型的注意力。在实践中，同样包含答案，1 万 token 的精简上下文，效果往往好过 10 万 token、夹杂大量无关内容的上下文。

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
| **系统提示词** | 找准"合适的高度（Right Altitude）"：既要具体到能引导行为，又不能管得太死，要给模型留出判断的空间；分好段落（角色、工作方式、输出格式） | 为每种情况写死板的 if-else 规则，*或者*只有一句含糊的话 |
| **工具定义** | 数量少、分工清楚、名称和描述明确；返回结果省 token（见[工具设计](./tool-design)） | 大量功能重叠的工具，模型分不清该用哪个 |
| **示例** | 只放几个有代表性、各不相同的示例 | 把一长串边界情况塞进提示词 |
| **检索数据** | 只放这一步需要的内容，并标注来源 | 为了"以防万一"，把整篇文档都塞进去 |
| **工具结果** | 简洁、结构化、可分页、错误信息有用 | 原样返回 50 KB 的 JSON |
| **历史** | 最近几轮原样保留，更早的压缩 | 所有内容一直留着 |

"合适的高度"这个说法和关于示例的建议都来自 Anthropic 的文章，其余是业界普遍认可的做法。

### 按需检索 vs 预先加载

把知识放进上下文，大体有两种策略：

- **预先加载（Preloading）**：一开始就检索所有可能相关的内容（经典 RAG），放进提示词。
- **按需检索（Just-in-time Retrieval）**：只给 Agent 一些轻量的*引用*（文件路径、URL、查询工具），它觉得需要时，再用工具去加载数据。

| | 预先加载 | 按需检索 |
|---|---|---|
| 延迟 | 一次检索，之后每步都快 | 运行中多出一些工具调用 |
| Token 消耗 | 高，而且很多可能用不上 | 只消耗真正需要的部分 |
| 时效性 | 停留在开始时的数据 | 读取当前数据 |
| 常见问题 | 无关内容多、上下文退化 | Agent 不知道该找什么 |
| 适用于 | 量小、稳定、每次都用得上的内容 | 大型文档库、代码库、探索性任务 |

Anthropic 的文章说，Claude Code 用的是**混合**方式：一部分上下文（比如项目说明文件）预先加载，其余的在需要时用文件搜索等工具去找。多数情况下都适合用混合方式：量小又每次都要用的内容预先加载，其他内容让 Agent 通过工具获取。

### 哪些东西该拿掉

上下文工程最核心的能力，是决定*不*发送什么。可以考虑拿掉的内容：

- **过时的工具结果**：Agent 读完一个文件并做完相应操作之后，原始内容往往可以拿掉，需要时再读一遍，成本很低。项目里的做法也是先清除旧的工具结果，再考虑写摘要。
- **重复的指令**：同一条规则在不同地方说了三遍。
- **用不上的工具**：每次调用时，工具定义都要占 token，还会干扰模型的选择。可以按任务加载工具集，或按需加载工具（见 [Skills](./skills)、[MCP](./mcp)）。
- **程序内部的记录信息**：计数器、内部 ID、调试信息。把它们留在状态里，不要放进上下文。
- **用不上的不可信文本**：每多放一个网页或一封邮件，就多一个可能被[提示词注入](./security)利用的入口。

### 长任务的上下文工程

如果任务太长，一个上下文窗口放不下，Anthropic 的文章给出了三种技巧：

1. **压缩（Compaction）**：把历史写成摘要，然后带着摘要继续（见[上下文压缩](./context-compaction)）。
2. **结构化笔记**：Agent 在上下文之外写笔记，之后再读回（见[上下文、状态与记忆](./context-state-memory)）。
3. **子 Agent 架构**：把目标明确的子任务交给子 Agent，它们各自从干净的上下文开始，做完后返回精简的结果（见[子 Agent](./subagents)）。

### 稳定前缀与缓存

上下文的排列顺序也会影响成本。提示词缓存通常要求输入开头的一段（即*前缀*）完全相同，才能生效。所以要把稳定的部分（系统提示词、工具定义）放在前面，变化的部分放在后面，不要每一轮都改系统提示词。把实时待办列表写进系统提示词虽然方便，但每次更新都会让缓存的前缀失效。项目里的做法是：通过工具结果返回待办列表，压缩时再把它原样写进摘要。

## 代码示例

拼装上下文时，把稳定的放前面，常变的放后面，并明确选择放进哪些内容：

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
容量不等于注意力。上下文又长又杂乱，会降低可靠性，每次调用也更贵。空间要留给相关的内容，不要什么都放。
:::

::: warning "指令越多，Agent 越可靠"
规则多到一定程度，就会互相冲突、被模型忽略，或者让模型顾不上任务本身。更好的做法是写一份清晰、有条理的提示词，再配上好用的工具和示例。
:::

::: warning "上下文工程就是一次性设计好提示词"
上下文每一步都在变。大部分工作是制定规则：工具结果用什么格式、什么时候清除或写摘要、检索什么、什么时候检索。
:::

## 讨论问题

- 找一个你用过的 Agent：第 20 步时，它的上下文里还有多少内容是有用的？你会怎么衡量？
- 什么情况下你会选择预先加载文档，而不是让 Agent 自己去搜索？
- 你的 Agent 有 40 个工具。有哪三种办法可以减少模型每次调用看到的内容？
- 改了系统提示词之后，怎么检验 Agent 是真的变好了，还是只是变得不一样了？（见[评估驱动开发](./eval-driven-development)）

## 参考资料

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025
- Liu et al., [Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172), 2023（TACL）
- Hong, Troynikov, Huber, [Context Rot: How Increasing Input Tokens Impacts LLM Performance](https://www.trychroma.com/research/context-rot), Chroma, 2025
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
