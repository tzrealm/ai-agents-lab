# 单 Agent 与多 Agent

> **一句话总结**：把工作拆给多个 Agent，在这几种情况下有用：任务有**可并行的广度**、子任务需要**干净、隔离的上下文**、不同角色需要不同的工具或提示词。步骤彼此紧密耦合时，拆分反而有害：Agent 会丢失上下文、做出**相互冲突的决定**，**token 成本**也成倍增加。先用单个 Agent，只在几乎不需要跨边界传递上下文的"接缝"处拆分。

## 背景与动机

单个 Agent 跑通之后，下一个念头往往是"多加几个 Agent"：规划者、研究员、程序员、审查员，各有各的人设。框架让这件事变得很容易，Agent 之间互相对话的架构图看起来也很唬人。

2025 年年中有两篇广为流传的公开文章，观点看似相反：

- Anthropic 的 [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) 报告说，一个主 Agent 搭配并行子 Agent 的系统，在他们内部的研究类评估中明显胜过单个 Agent。
- Cognition 的 [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents) 则认为，大多数多 Agent 架构很脆弱，默认应该使用单线程的 Agent。

仔细读会发现，两者的共识多于分歧：答案都取决于**各部分工作之间需要共享多少上下文**。本文把这一点变成一个可以落地的决策。

## 核心概念

### 这里的"多 Agent"指什么

多 Agent 系统（Multi-Agent System）运行不止一个 LLM 循环，每个循环有**自己的上下文窗口**，再由某种机制协调它们。协调方式可以是：

- **层级式**：主 Agent 把任务委派给[子 Agent（Subagent）](/zh/agents/subagents)，再合并它们返回的结果（编排者-工作者）。
- **对等式**：Agent 之间相互移交控制权或传递消息（[Agent 团队、移交](/zh/agents/agent-teams)）。

一个调用很多工具的 Agent 仍然只是一个 Agent；一个多次调用 LLM、中间由固定代码衔接的[工作流](/zh/agents/workflow-vs-agent)也是如此。

```mermaid
flowchart LR
    subgraph S[单 Agent]
        direction TB
        L1[LLM 循环] <--> T1[工具]
    end
    subgraph M[多 Agent]
        direction TB
        Lead[主 Agent] --> W1[工作者 1]
        Lead --> W2[工作者 2]
        Lead --> W3[工作者 3]
        W1 --> Lead
        W2 --> Lead
        W3 --> Lead
    end
```

### 拆分什么时候有用

| 原因 | 为什么有用 | 例子 |
|---|---|---|
| **可并行的广度** | 相互独立的子任务同时运行，耗时下降，覆盖面更广 | 调研十家公司；梳理多个子主题 |
| **上下文隔离（Context Isolation）** | 每个工作者只看到自己的子任务，噪声（原始网页、日志、失败的尝试）不会进入主 Agent | 一个搜索子 Agent 读了 20 个网页，只返回 10 行摘要 |
| **专业化** | 每个角色有不同的提示词、工具、权限，甚至不同的模型 | 只读的审查者；用便宜的模型做批量摘要 |
| **旁观者视角** | 没看过作者推理过程的审查者，只就产出本身做判断 | [评估者-优化者](/zh/agents/orchestrator-evaluator)循环中的评审者 |

Anthropic 那篇研究系统的文章，是前两点最有力的公开证据。他们以 Claude Opus 4 为主 Agent、Claude Sonnet 4 为子 Agent 的系统，在内部研究评估中比单 Agent 的 Claude Opus 4 高出 **90.2%**。他们在 BrowseComp 上的分析还发现，**仅 token 用量一项就解释了 80% 的性能差异**——多 Agent 之所以有效，很大程度上是因为它让系统能在彼此独立的上下文窗口里并行地花掉更多 token。

### 拆分什么时候有害

| 代价 | 会出什么问题 |
|---|---|
| **丢失上下文** | 工作者只知道任务描述里写的东西。漏掉目标、约束或之前的决定，它就会回答一个略有偏差的问题 |
| **相互冲突的行动** | 并行的 Agent 会做出各自隐含的选择（风格、命名、假设），最后拼不到一起 |
| **协调开销** | 规划、写任务描述、合并、解决冲突，都是额外的 LLM 调用和额外的故障点 |
| **token 成本** | 每个 Agent 都有自己的系统提示词、历史和工具结果 |
| **调试更难** | 故障分散在多份执行记录里；问题可能出在交接环节，而不在任何单个 Agent |

Cognition 的文章提出了两条原则：*"Share context, and share full agent traces, not just individual messages"*（共享上下文，而且要共享完整的 Agent 执行轨迹，而不只是单条消息），以及 *"Actions carry implicit decisions, and conflicting decisions carry bad results"*（行动隐含着决定，相互冲突的决定会带来糟糕的结果）。他们举的例子是：把"做一个 Flappy Bird 克隆"拆成"背景"和"小鸟"两个子任务，结果背景是另一种视觉风格，小鸟也和背景不搭，最后的 Agent 只能去调和两块互不兼容的成果。

Anthropic 的文章也量化了成本：Agent 通常消耗聊天交互约 **4 倍**的 token，而他们的多 Agent 系统约为 **15 倍**。文章还列出了多 Agent 不适合的场景：所有 Agent 需要同一份上下文、或彼此之间依赖很多的领域，以及大多数编程任务——编程中真正可并行的子任务比研究少。

### 调和两种观点

关键变量是**有多少上下文必须跨越 Agent 之间的边界**，以及 Agent 是否会**写入**共享状态。

```mermaid
flowchart TD
    Q[新任务] --> A{子任务<br/>相互独立？}
    A -->|否| S[单 Agent]
    A -->|是| B{工作者写入<br/>共享状态？}
    B -->|是| C["单写者 +<br/>只读助手"]
    B -->|否| D{价值值得<br/>额外 token？}
    D -->|否| S
    D -->|是| M["编排者 +<br/>并行工作者"]
```

研究以读为主、范围宽：大量相互独立的搜索，最后汇总一次。编程以写为主、耦合紧：每一处修改都约束着下一处。这就是为什么研究系统的文章认为多 Agent 很有吸引力，而偏重编程的文章却对它提出警告。

Cognition 自己在 2026 年 4 月的后续文章 [Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working) 得出了同样的结论：让额外的 Agent 贡献**分析和审查**、而**写操作保持单线程**的架构是有效的（上下文干净的代码审查者、把更强的模型当作工具来求助、由管理者委派有边界的子任务）；而无结构的并行写入"蜂群"大多行不通。

### 实用检查清单

在加第二个 Agent 之前，先问自己：

1. **一个 Agent 配上更好的工具或更好的[上下文工程](/zh/agents/context-engineering)能不能搞定？**先试这个。
2. **接缝在哪里？**列出各个子任务，以及每个子任务需要知道什么。如果不把整段历史贴进去就写不出某个工作者的任务描述，说明接缝选错了。
3. **谁来写？**尽量只有一个写者。助手负责读取、搜索、分析和审查。
4. **返回什么？**定义好返回格式（精简笔记、一个结论、一个 diff），而不是"工作者说什么算什么"。
5. **值不值？**拿 token 的倍增和更好答案带来的价值做比较。
6. **两种方案都能评估吗？**用同一套评估集分别跑单 Agent 和多 Agent 版本，只有拆分版本在数据上胜出才保留它。

## 代码示例

最小可用的拆分：主 Agent 把相互独立的问题分发给拥有全新上下文的工作者，再合并它们的简短答案。注意，工作者拿到的是一份完整的任务描述，此外什么都没有。

```python
from concurrent.futures import ThreadPoolExecutor

def worker(llm, subtask: str) -> str:
    # Fresh context: only this subtask, plus an explicit return format.
    messages = [{"role": "user", "content":
        f"Task: {subtask}\nReturn at most 5 bullet points with sources."}]
    return llm.run_agent_loop(system="You are a research worker.", messages=messages)

def lead(llm, question: str, subtasks: list[str]) -> str:
    with ThreadPoolExecutor(max_workers=4) as pool:
        notes = list(pool.map(lambda st: worker(llm, st), subtasks))
    merged = "\n\n".join(f"## {st}\n{n}" for st, n in zip(subtasks, notes))
    return llm.complete(f"Question: {question}\nFindings:\n{merged}\nWrite the answer.")
```

完整、带测试的版本——包括动态规划、搜索工具、评估者循环和人工审批——见本阶段项目 [`06-research-assistant`](/zh/projects/06-research-assistant)。

## 常见误区

::: warning "Agent 越多，越聪明"
额外的 Agent 增加的是容量（更多 token、更多并行搜索），而不是判断力。如果任务需要一条连贯的推理链，拆分只会把它打碎。
:::

::: warning "给每个 Agent 一个人设，它们就会像团队一样协作"
角色名（"你是架构师"）并不会带来共同的理解。Agent 之间只共享你明确传过去的东西。
:::

::: warning "多 Agent 更便宜，因为工作者用的是小模型"
便宜的工作者可以降低单个 token 的价格，但总 token 数通常会大幅上升。要衡量整个系统，而不是某一次调用。
:::

::: warning "在研究上有效，在编程上也一定有效"
当 Agent 要写入共享状态时，同样的架构表现会截然不同。并行的写者需要明确的归属边界和隔离，否则会互相覆盖。
:::

## 讨论问题

- 拿一个你自动化过的任务来看：天然的接缝在哪里？有多少上下文需要跨过它？
- 为了让工作者不偏到兄弟任务上去，你会在它的任务描述里写些什么？
- 在相同 token 预算下，你会怎样设计评估，公平地比较单 Agent 和多 Agent 版本？
- 什么时候"单写者 + 只读助手"还不够用？

## 参考资料

- Anthropic，[How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)（2025 年 6 月）
- Walden Yan（Cognition），[Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents)（2025 年 6 月）
- Walden Yan（Cognition），[Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working)（2026 年 4 月）
- Anthropic，[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
