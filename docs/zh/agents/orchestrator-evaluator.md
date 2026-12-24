# 编排者-执行者与评估者-优化者

> **一句话总结**：**编排者-执行者**（Orchestrator-Workers）由一个中心 LLM 根据*当前这个输入*决定拆出哪些子任务，分派给执行者，再汇总结果。没法事先列出子任务时用它。**评估者-优化者**（Evaluator-Optimizer）由生成者和评审者循环配合：一个写，一个提意见。评估标准清楚，而且改了确实会变好时用它。两者都需要明确的预算：多少个执行者、多少轮、什么时候停。

## 背景与动机

[工作流模式](./workflow-patterns)里的几种模式，结构是固定的。比如分段（Sectioning），跑的是你在代码里写好的子任务。但很多真实任务，每次的拆法都不一样："调研这个市场"、"修复这个跨整个代码库的 bug"、"总结这五份报告里有哪些变化"。合适的子任务取决于输入本身。

Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 介绍了两种模式，介于固定工作流和完全自主的 Agent 之间：

- **编排者-执行者**：由一个中心 LLM 动态拆解任务，分派给多个执行者 LLM，再综合它们的结果（原文："a central LLM dynamically breaks down tasks, delegates them to worker LLMs, and synthesizes their results"）。
- **评估者-优化者**：一次 LLM 调用生成回答，另一次在循环中给出评估和反馈（原文："one LLM call generates a response while another provides evaluation and feedback in a loop"）。

两者很适合一起用：编排者汇总多个执行者的成果，得到初稿，再由评估循环修改完善。这个组合就是本阶段的项目 [`06-research-assistant`](/zh/projects/06-research-assistant)。

## 核心概念

### 编排者-执行者

```mermaid
flowchart TD
    Q[输入] --> O[编排者：<br/>规划子任务]
    O --> W1[执行者 1]
    O --> W2[执行者 2]
    O --> W3[执行者 N]
    W1 --> S[综合]
    W2 --> S
    W3 --> S
    S --> A[回答]
```

按原文的说法，它和分段的关键区别在于：子任务*不是预先定义的*，而是由编排者根据具体输入决定。文中的例子：每次都要修改多个文件的编程产品，以及需要从多个来源收集和分析信息的搜索任务。

这个模式有三个部分需要你来设计：

**1. 动态拆解（Dynamic Decomposition）。** 编排者返回结构化的计划（比如 JSON：`id`、`title`、`objective`、`query`）。要用代码校验这份计划：限制子任务数量、补默认值、拒绝空计划。Anthropic 在多 Agent 研究系统的文章里提到，Agent 很难判断一个任务该投入多少精力，于是他们把投入多少的规则写进了提示词，大致是：简单的事实查找用 1 个 Agent、3–10 次工具调用；直接比较用 2–4 个子 Agent；复杂研究用 10 个以上。

**2. 执行者提示词。** 执行者只知道你告诉它的东西。同一篇文章列出了每个子 Agent 需要的内容：**目标、输出格式、该用哪些工具和信息来源，以及清晰的任务边界**。指令太短太含糊，就会出现重复劳动和遗漏。

```text
<subtask id="s2" title="Costs and risks">
<objective>Find the costs and failure modes.</objective>
<suggested_query>token cost coordination conflict</suggested_query>
<output_format>3-6 bullet points, each ending with [doc-id].</output_format>
<boundaries>Use at most 3 searches. Other workers cover other angles.</boundaries>
</subtask>
```

**3. 合并结果。** 执行者返回的是**精简后**的结果，不是工具的原始输出。负责综合的一方接下来要处理：

| 合并时的问题 | 怎么做 |
|---|---|
| 执行者失败 | 用其余结果继续，并注明缺了什么 |
| 重复 | 按来源或论点去重 |
| 矛盾 | 把矛盾明确写出来，不要取个折中就当没事 |
| 出处 | 每条论点都保留引用 |
| 顺序 | 按计划的顺序返回，不按完成的先后，保证结果可复现 |

### 评估者-优化者

```mermaid
flowchart LR
    G[生成者：<br/>初稿] --> E{评估者：<br/>达标吗？}
    E -->|有问题| R[根据反馈<br/>修改]
    R --> E
    E -->|通过| Out[输出]
    E -->|达到轮数上限| Out
```

原文认为，如果**评估标准清楚**，而且**反复修改能带来可衡量的提升**，这个模式效果就很好。可以看两点：人给出反馈后，输出能不能明显变好；LLM 能不能给出类似的反馈。文中的例子：文学翻译，评估者能指出译者漏掉的细微之处；复杂搜索，由评估者决定要不要继续搜。

设计要点：

- **明确的标准。** 只问"好不好？"，得到的结论会很含糊。写成"有 Recommendation 小节；每个要点都以引用结尾；只引用已知来源"，结论才能检查。
- **结构化的结论。** 要求返回 `{"approved": bool, "issues": [...]}` 这样的 JSON，并在代码里解析。解析失败一律视为"未通过"。
- **独立的上下文。** 不要让评审者看到生成者的推理过程。评审者从头看起，才会只看输出本身好不好，不受写作思路的影响。
- **加上确定性检查。** 凡是代码能检查的（schema、长度、链接是否可访问、测试是否通过），都应该先用代码检查，或者直接用代码代替 LLM。

### 停止条件

每个循环都必须能停下来。同时使用多个条件：

| 条件 | 原因 |
|---|---|
| 评估者通过 | 正常退出 |
| 轮数上限（例如 3） | 评审者太严、生成者又改不动，可能一直循环下去 |
| 没有进展（修改后与上一版几乎相同） | 再多跑几轮也只是浪费 token |
| token 或时间预算 | 成本和延迟的硬上限 |

如果循环停下时还没通过，要**明确告诉**后续环节。在项目里，人工审核者会看到"evaluator NOT satisfied"和未解决的问题，参见[人工介入](./human-in-the-loop)。

## 代码示例

以下代码片段来自本阶段项目。编排者的主流程是规划、分派、合并、修改完善、审批：

<<< @/../projects/06-research-assistant/orchestrator.py#research

用线程池并行分派。某个执行者崩溃，只会变成一个失败结果，不会拖垮整次运行；结果按计划顺序返回：

<<< @/../projects/06-research-assistant/orchestrator.py#dispatch

带三种停止条件的评估者-优化者循环：

<<< @/../projects/06-research-assistant/evaluator.py#refine

在项目里运行 `uv run python main.py --yes --strict`，可以看到评估者一直不通过时，轮数上限怎样让循环停下来。

## 常见误区

::: warning "编排者-执行者不过是多了几步的并行化"
区别在于谁来决定怎么拆。如果子任务由你的代码列出，那是分段；如果由模型针对每个输入来决定，那才是编排者-执行者，相应的校验也都要做。
:::

::: warning "编排者应该把自己的全部上下文转发给执行者"
这会破坏上下文隔离，还会让 token 成倍增加。应该给执行者一份完整、但*只讲这个子任务*的描述。
:::

::: warning "模型可以在同一段对话里给自己的作品打分"
在同一个上下文里给自己挑错，容易受写初稿时那套思路的影响。单独调用一次评估，并给出明确标准，会更可靠。
:::

::: warning "轮数越多，结果越好"
越往后，提升越小；评审标准含糊时，草稿还可能改来改去没有进步。要给轮数设上限，并跟踪分数是否真的在提高。
:::

## 讨论问题

- 分派执行者之前，你会对编排者的计划做哪些校验？
- 你的评估者对 100% 的初稿都给了通过。这是好消息吗？你会怎么核实？
- 你的评估标准里，哪些可以不用 LLM、改用代码来检查？
- 达到轮数上限时，系统应该返回最后一稿、得分最高的一稿，还是什么都不返回？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Madaan et al., [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/abs/2303.17651)（2023）
- 动手实践：[`06-research-assistant`](/zh/projects/06-research-assistant)
