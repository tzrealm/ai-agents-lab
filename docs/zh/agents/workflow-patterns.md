# 工作流模式：链式、路由、并行

> **一句话总结**：三种"路径预先定义"的模式覆盖了大多数 LLM 流水线。**提示词链（Prompt Chaining）**把任务拆成固定的步骤，步骤之间用代码**关卡（Gate）**把关；**路由（Routing）**先对输入分类，再交给专门的处理器；**并行化（Parallelization）**要么同时运行相互独立的部分（**分段，Sectioning**），要么把同一任务跑多次再汇总（**投票，Voting**）。三者的控制流都在你的代码里，因此比 Agent 更便宜、更可预测。

## 背景与动机

[工作流与 Agent 的区别](/zh/agents/workflow-vs-agent)已经划清了界限：在工作流中，由你的代码决定步骤。但"工作流"并不是单一的东西。Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 总结了五种反复出现的模式，其中前三种——链式、路由和并行化——的**形状是事先已知、固定不变的**。（另外两种，编排者-工作者和评估者-优化者，见[下一篇](/zh/agents/orchestrator-evaluator)。）

它们都建立在**增强型 LLM（Augmented LLM）**之上，用原文的话说是 *"an LLM enhanced with augmentations such as retrieval, tools, and memory"*（用检索、工具和记忆等能力增强过的 LLM）。下面图中的每个方框，都是一次这样的调用。

叫得出这些模式的名字有两个好处：你能在框架里认出它们（一个带条件边的 [LangGraph](/zh/agents/langgraph) 图，通常就是路由）；在动手构建 Agent 之前，你会先选能解决问题的最简单模式。

## 核心概念

### 提示词链

> *"Prompt chaining decomposes a task into a sequence of steps, where each LLM call processes the output of the previous one."*
>
> （译文：提示词链把任务分解为一系列步骤，每次 LLM 调用处理上一步的输出。）

步骤之间可以加上**关卡**：用程序做检查，如果中间结果偏离了轨道，就中止或改道。

```mermaid
flowchart LR
    In[输入] --> C1[LLM：写大纲]
    C1 --> G{关卡：<br/>符合标准？}
    G -->|通过| C2[LLM：写草稿]
    G -->|不通过| X[中止或重试]
    C2 --> C3[LLM：翻译]
    C3 --> Out[输出]
```

- **适用场景**：任务能清晰地分解为固定的子任务。原文把这种取舍描述为：用更高的延迟换取更高的准确率，因为每次 LLM 调用要做的事都更简单了。
- **原文中的例子**：先写营销文案，再翻译；先写文档大纲，对照标准检查，再写正文。
- **关卡**就是普通代码：JSON Schema 校验、长度限制、"大纲是不是正好 5 节？"、检查必填字段的正则表达式、单元测试。

### 路由

> *"Routing classifies an input and directs it to a specialized followup task."*
>
> （译文：路由对输入进行分类，并把它导向专门的后续任务。）

```mermaid
flowchart LR
    In[输入] --> R{路由器}
    R -->|退款| H1[退款流程]
    R -->|技术| H2[技术支持]
    R -->|一般| H3[常见问题]
    H1 --> Out[输出]
    H2 --> Out
    H3 --> Out
```

- **适用场景**：输入可以分成几个明显不同、分开处理效果更好的类别，并且分类本身能做得准确——无论是用 LLM 还是用传统分类器。
- **原文中的例子**：把客服问题（一般咨询、退款请求、技术支持）分别导向不同的下游流程；把简单问题交给更小、更便宜的模型，难题交给能力更强的模型。
- **为什么有用**：每个处理器都有一个聚焦的提示词。试图让一个提示词兼顾所有类别，往往会让它在某些类别上变差。

### 并行化

> *"LLMs can sometimes work simultaneously on a task and have their outputs aggregated programmatically."*
>
> （译文：LLM 有时可以同时处理一个任务，再由程序汇总它们的输出。）

两种变体：

| 变体 | 并行运行的是什么 | 汇总方式 | 原文中的例子 |
|---|---|---|---|
| **分段** | *不同的*、相互独立的子任务 | 把各部分组合起来 | 一个调用回答用户，另一个同时筛查不当内容；每个调用评估模型输出的一个不同方面 |
| **投票** | *同一个*任务跑多次 | 投票、设阈值或挑最好的 | 用几个提示词分别审查代码漏洞；用多个提示词判断内容是否不当，通过投票阈值平衡误报和漏报 |

```mermaid
flowchart LR
    In[输入] --> P1[LLM：方面 A]
    In --> P2[LLM：方面 B]
    In --> P3[LLM：方面 C]
    P1 --> Agg[代码<br/>汇总]
    P2 --> Agg
    P3 --> Agg
    Agg --> Out[输出]
```

- **适用场景**：子任务可以并行以提速，或者需要多个视角、多次尝试来提高置信度。
- **分段**可以看作多 Agent 研究在工作流里的"近亲"——只不过拆分方式由你固定，而不是由模型决定。
- **投票**是用 token 换可靠性。当输出能被机械地比较时（一个标签、是/否、一个分数）效果最好。

### 如何选择

| 问题 | 模式 |
|---|---|
| 步骤 B 必须用到步骤 A 的输出？ | 链式 |
| 不同的输入需要不同的处理？ | 路由 |
| 各部分彼此独立？ | 分段 |
| 单次回答不够可靠？ | 投票 |
| 没法事先列出子任务？ | 不是固定工作流 → [编排者-工作者](/zh/agents/orchestrator-evaluator) |

这些模式可以组合。一个典型的客服流水线会先**路由**，在每个分支里跑一条**链**，同时与主回答**分段**并行地做一次安全检查。

## 代码示例

三种模式都只需在一个 `llm(prompt) -> str` 函数外面写几行普通 Python，不需要框架。

```python
from concurrent.futures import ThreadPoolExecutor

def chain_with_gate(llm, topic: str) -> str:
    outline = llm(f"Write a 5-point outline about {topic}. One point per line.")
    points = [p for p in outline.splitlines() if p.strip()]
    if len(points) != 5:                      # gate: plain code, not another LLM
        raise ValueError(f"Outline has {len(points)} points, expected 5")
    return llm(f"Write a short article from this outline:\n{outline}")

HANDLERS = {
    "refund": "You handle refunds. Ask for the order id.",
    "technical": "You are a support engineer. Ask for logs.",
    "general": "You answer general product questions.",
}

def route(llm, ticket: str) -> str:
    label = llm(f"Classify as one of {list(HANDLERS)}. Reply with the label only.\n{ticket}")
    system = HANDLERS.get(label.strip().lower(), HANDLERS["general"])  # safe fallback
    return llm(f"{system}\n\nTicket: {ticket}")

def vote(llm, code: str, n: int = 3) -> bool:
    prompt = f"Does this code contain a security vulnerability? Answer YES or NO.\n{code}"
    with ThreadPoolExecutor(max_workers=n) as pool:
        answers = list(pool.map(lambda _: llm(prompt), range(n)))
    yes = sum(a.strip().upper().startswith("YES") for a in answers)
    return yes >= 2                            # threshold chosen for your error costs
```

只有当各次运行的结果可能不同时，投票才能带来新信息——要么用不同的提示词（就像原文的例子那样），要么依靠模型自身的采样随机性。在确定性设置下用完全相同的提示词，得到的票也完全相同。

## 常见误区

::: warning "链式只是把一个长提示词拆开而已"
价值在于**关卡**，以及每一步都变得更简单。步骤之间没有检查的链，只会把早期的错误一路传到最后。
:::

::: warning "路由器粗糙一点没关系，处理器会兜底"
被分错类的输入，会从一个"专家"那里得到一个自信但错误的回答。要单独衡量路由准确率，并且始终保留一条兜底路由。
:::

::: warning "投票总能提高准确率"
如果几次运行有同样的盲点，它们会一致地给出同一个错误答案。投票能对抗随机错误，对系统性错误无能为力。
:::

::: warning "并行就是多 Agent"
子任务固定的分段是工作流。只有在运行时由模型决定如何拆分，它才成为编排者-工作者。
:::

## 讨论问题

- 挑一条你做过或见过的链：哪一步最需要加关卡？关卡要检查什么？
- 你会怎样把路由器和它后面的处理器分开评估？
- 什么时候值得为投票付出 3 倍的 token？在你的领域里，一个错误答案的代价是什么？
- 画一条同时用到三种模式的流水线。你会把关卡放在哪里？

## 参考资料

- Anthropic，[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)（2024 年 12 月）
- Anthropic，[Claude Cookbooks: agent patterns](https://github.com/anthropics/claude-cookbooks/tree/main/patterns/agents)——这些工作流的参考 notebook
