# 单 Agent 与多 Agent

> **一句话总结**：把工作拆给多个 Agent，在这几种情况下有用：任务**涉及面广、能并行**，子任务需要**干净、隔离的上下文**，或不同角色需要不同的工具或提示词。如果步骤之间联系紧密，拆分反而有害：Agent 会丢失上下文、做出**相互冲突的决定**，**token 成本**也成倍增加。先用单个 Agent；要拆，就从几乎不用互相传递上下文的地方拆开。

## 背景与动机

单个 Agent 跑通之后，下一个念头往往是"多加几个 Agent"：规划者、研究员、程序员、审查员，各有各的人设。框架让这件事变得很容易，Agent 之间互相对话的架构图看起来也很厉害。

2025 年年中有两篇很有名的公开文章，观点看似相反：

- Anthropic 的 [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) 报告说，一个主 Agent 搭配并行子 Agent 的系统，在他们内部的研究类评估中明显胜过单个 Agent。
- Cognition 的 [Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents) 则认为，大多数多 Agent 架构很脆弱，默认应该使用单线程的 Agent。

仔细读会发现，两篇文章的共识多于分歧，都认为答案取决于**各部分工作之间需要共享多少上下文**。这篇文章就讲怎样据此做出选择。

## 核心概念

### 这里的"多 Agent"指什么

多 Agent 系统（Multi-Agent System）运行不止一个 LLM 循环，每个循环有**自己的上下文窗口**，再由某种机制协调它们。协调方式可以是：

- **层级式**：主 Agent 把任务交给[子 Agent（Subagent）](/zh/agents/subagents)，再合并它们返回的结果（编排者-执行者）。
- **对等式**：Agent 之间相互交接控制权或传递消息（[Agent 团队、交接](/zh/agents/agent-teams)）。

一个 Agent 调用再多工具，仍然只是一个 Agent。多次调用 LLM、中间用固定代码衔接的[工作流](/zh/agents/workflow-vs-agent)，也不算多 Agent。

```mermaid
flowchart LR
    subgraph S[单 Agent]
        direction TB
        L1[LLM 循环] <--> T1[工具]
    end
    subgraph M[多 Agent]
        direction TB
        Lead[主 Agent] --> W1[执行者 1]
        Lead --> W2[执行者 2]
        Lead --> W3[执行者 3]
        W1 --> Lead
        W2 --> Lead
        W3 --> Lead
    end
```

### 拆分什么时候有用

| 原因 | 为什么有用 | 例子 |
|---|---|---|
| **涉及面广、能并行** | 相互独立的子任务同时运行，耗时更短，覆盖面更广 | 调研十家公司；梳理多个子主题 |
| **上下文隔离（Context Isolation）** | 每个执行者只看到自己的子任务，无关内容（原始网页、日志、失败的尝试）不会进入主 Agent | 一个搜索子 Agent 读了 20 个网页，只返回 10 行摘要 |
| **专业分工** | 每个角色有不同的提示词、工具、权限，甚至不同的模型 | 只读的审查者；用便宜的模型做批量摘要 |
| **旁观者视角** | 审查者没看过作者的推理过程，只看结果本身好不好 | [评估者-优化者](/zh/agents/orchestrator-evaluator)循环中的评审者 |

Anthropic 那篇研究系统的文章，是前两点最有力的公开证据。他们的系统用 Claude Opus 4 做主 Agent、Claude Sonnet 4 做子 Agent，在内部研究评估中比单 Agent 的 Claude Opus 4 高出 **90.2%**。他们在 BrowseComp 上的分析还发现，**仅 token 用量一项就解释了 80% 的性能差异**。也就是说，多 Agent 之所以有效，很大程度上是因为系统能在多个独立的上下文窗口里并行工作，用上更多 token。

### 拆分什么时候有害

| 代价 | 会出什么问题 |
|---|---|
| **丢失上下文** | 执行者只知道任务描述里写的东西。漏掉目标、约束或之前的决定，它回答的就不完全是你要问的问题 |
| **相互冲突的行动** | 并行的 Agent 会各自做出一些没说出来的选择（风格、命名、假设），最后拼不到一起 |
| **协调开销** | 规划、写任务描述、合并、解决冲突，都要多调用 LLM，也多了出错的地方 |
| **token 成本** | 每个 Agent 都有自己的系统提示词、历史和工具结果 |
| **调试更难** | 问题分散在多份执行记录里；也可能每个 Agent 都没错，错在交接环节 |

Cognition 的文章提出了两条原则：*"Share context, and share full agent traces, not just individual messages"*（要共享上下文，而且要共享 Agent 完整的执行过程，不能只共享单条消息），以及 *"Actions carry implicit decisions, and conflicting decisions carry bad results"*（每个行动背后都有没说出来的决定，这些决定互相冲突，结果就会很差）。他们举的例子是：把"做一个 Flappy Bird 克隆"拆成"背景"和"小鸟"两个子任务，结果背景的画风不对，小鸟也和背景不搭，最后的 Agent 只能想办法把两块合不到一起的东西拼起来。

Anthropic 的文章也给出了成本数字：Agent 用的 token 通常约为聊天的 **4 倍**，他们的多 Agent 系统约为 **15 倍**。文章还列出了不适合多 Agent 的场景：所有 Agent 需要同一份上下文，或彼此之间依赖很多；还有大多数编程任务，因为编程中真正能并行的子任务比研究少。

### 两种观点怎么统一

关键看两点：**Agent 之间必须传递多少上下文**，以及 Agent 会不会**写入**共享状态。

```mermaid
flowchart TD
    Q[新任务] --> A{子任务<br/>相互独立？}
    A -->|否| S[单 Agent]
    A -->|是| B{执行者写入<br/>共享状态？}
    B -->|是| C["只有一个写入者 +<br/>只读助手"]
    B -->|否| D{值得多花<br/>token 吗？}
    D -->|否| S
    D -->|是| M["编排者 +<br/>并行执行者"]
```

研究以读为主，范围广：大量相互独立的搜索，最后汇总一次。编程以写为主，前后联系紧密：每一处修改都会限制下一处怎么改。所以，讲研究系统的文章认为多 Agent 很有用，而偏重编程的文章却提醒大家别用。

Cognition 自己在 2026 年 4 月的后续文章 [Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working) 得出了同样的结论：如果额外的 Agent 只做**分析和审查**，**写操作保持单线程**，这样的架构是有效的，例如上下文干净的代码审查者、把更强的模型当作工具来求助、由管理者分派范围明确的子任务。如果一大群 Agent 没有组织地并行写入，大多行不通。

### 实用检查清单

在加第二个 Agent 之前，先问自己：

1. **一个 Agent 配上更好的工具或更好的[上下文工程](/zh/agents/context-engineering)能不能搞定？** 先试这个。
2. **从哪里拆？** 列出各个子任务，以及每个子任务需要知道什么。如果不把整段历史贴进去，就写不出某个执行者的任务描述，说明拆的地方不对。
3. **谁来写？** 尽量只让一个 Agent 写入。助手负责读取、搜索、分析和审查。
4. **返回什么？** 定好返回格式（精简笔记、一个结论、一个 diff），不能执行者说什么就收什么。
5. **值不值？** 估算 token 会多花几倍，再看更好的答案值不值这个价。
6. **两种方案都能评估吗？** 用同一套评估集分别跑单 Agent 和多 Agent 版本，只有数据证明拆分版本更好，才保留它。

## 代码示例

最小可用的拆分：主 Agent 把相互独立的问题分给几个执行者，每个执行者都从全新的上下文开始，最后合并它们的简短答案。注意，执行者只拿到一份完整的任务描述，别的什么都没有。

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

完整、带测试的版本包括动态制定计划、搜索工具、评估者循环和人工审批，见本阶段项目 [`06-research-assistant`](/zh/projects/06-research-assistant)。

## 常见误区

::: warning "Agent 越多，越聪明"
多加 Agent，增加的是处理量（更多 token、更多并行搜索），不是判断力。如果任务需要从头到尾连贯地推理，拆分只会把思路打断。
:::

::: warning "给每个 Agent 一个人设，它们就会像团队一样协作"
角色名（"你是架构师"）并不会带来共同的理解。Agent 之间只共享你明确传过去的东西。
:::

::: warning "多 Agent 更便宜，因为执行者用的是小模型"
便宜的执行者可以降低单个 token 的价格，但总 token 数通常会大幅上升。要衡量整个系统，而不是某一次调用。
:::

::: warning "在研究上有效，在编程上也一定有效"
一旦 Agent 要写入共享状态，同样的架构表现会完全不同。多个 Agent 并行写入时，要明确各自负责哪些内容，并互相隔离，否则会互相覆盖。
:::

## 讨论问题

- 拿一个你自动化过的任务来看：从哪里拆最自然？拆开后，两边需要传递多少上下文？
- 为了不让执行者做到别人的子任务上去，你会在它的任务描述里写些什么？
- 在相同 token 预算下，你会怎样设计评估，公平地比较单 Agent 和多 Agent 版本？
- 什么时候"只有一个写入者 + 只读助手"还不够用？

## 参考资料

- Anthropic，[How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)（2025 年 6 月）
- Walden Yan（Cognition），[Don't Build Multi-Agents](https://cognition.com/blog/dont-build-multi-agents)（2025 年 6 月）
- Walden Yan（Cognition），[Multi-Agents: What's Actually Working](https://cognition.com/blog/multi-agents-working)（2026 年 4 月）
- Anthropic，[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
