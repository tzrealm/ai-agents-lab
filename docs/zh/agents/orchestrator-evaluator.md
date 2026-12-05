# 编排者-工作者与评估者-优化者

> **一句话总结**：**编排者-工作者（Orchestrator-Workers）**让一个中心 LLM 针对*当前这个输入*决定要拆出哪些子任务，把它们委派给工作者，再汇总结果——适用于无法事先列出子任务的场景。**评估者-优化者（Evaluator-Optimizer）**让生成者和评审者在循环中配合——适用于评估标准清晰、而且修改能带来可衡量提升的场景。两者都需要明确的预算：多少个工作者、多少轮、什么时候停。

## 背景与动机

[工作流模式](./workflow-patterns)里的几种模式形状是固定的。比如分段（Sectioning），跑的是你在代码里写好的子任务。但很多真实任务每次的拆法都不一样："调研这个市场"、"修复这个跨整个代码库的 bug"、"总结这五份报告里有哪些变化"。合适的子任务取决于输入本身。

Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 针对固定工作流和完全自主的 Agent 之间的这片地带，介绍了两种模式：

- **编排者-工作者**：由一个中心 LLM 动态拆解任务，委派给多个工作者 LLM，再综合它们的结果（原文："a central LLM dynamically breaks down tasks, delegates them to worker LLMs, and synthesizes their results"）。
- **评估者-优化者**：一次 LLM 调用生成回答，另一次在循环中给出评估和反馈（原文："one LLM call generates a response while another provides evaluation and feedback in a loop"）。

两者天然可以组合：编排者汇总多个工作者的成果得到初稿，再由评估循环打磨。这个组合就是本阶段的项目 [`06-research-assistant`](/zh/projects/06-research-assistant)。

## 核心概念

### 编排者-工作者

```mermaid
flowchart TD
    Q[输入] --> O[编排者：<br/>规划子任务]
    O --> W1[工作者 1]
    O --> W2[工作者 2]
    O --> W3[工作者 N]
    W1 --> S[综合]
    W2 --> S
    W3 --> S
    S --> A[回答]
```

按原文的说法，它和分段的关键区别在于：子任务*不是预先定义的*，而是由编排者根据具体输入决定。文中的例子：每次都要修改多个文件的编程产品，以及需要从多个来源收集和分析信息的搜索任务。

这个模式有三个部分需要你来设计：

**1. 动态拆解（Dynamic Decomposition）。** 编排者返回结构化的计划（比如 JSON：`id`、`title`、`objective`、`query`）。在代码里校验它：限制子任务数量、补默认值、拒绝空计划。Anthropic 在多 Agent 研究系统的文章里提到，Agent 很难判断不同任务该投入多少力气，于是他们把规模规则写进了提示词——大致是：简单的事实查找用 1 个 Agent、3–10 次工具调用；直接比较用 2–4 个子 Agent；复杂研究用 10 个以上。

**2. 工作者提示词。** 工作者只知道你告诉它的东西。同一篇文章列出了每个子 Agent 需要的内容：**目标、输出格式、工具和信息来源的指引，以及清晰的任务边界**。简短含糊的指令会导致重复劳动和遗漏。

```text
<subtask id="s2" title="Costs and risks">
<objective>Find the costs and failure modes.</objective>
<suggested_query>token cost coordination conflict</suggested_query>
<output_format>3-6 bullet points, each ending with [doc-id].</output_format>
<boundaries>Use at most 3 searches. Other workers cover other angles.</boundaries>
</subtask>
```

**3. 合并结果。** 工作者返回的是**精简后**的结果，而不是原始工具输出。综合者接下来要处理：

| 合并时的问题 | 怎么做 |
|---|---|
| 工作者失败 | 用其余结果继续，并注明缺口 |
| 重复 | 按来源或论点去重 |
| 矛盾 | 把矛盾摆出来，不要折中抹平 |
| 出处 | 每条论点都保留引用 |
| 顺序 | 按计划顺序而不是完成顺序返回，保证可复现 |

### 评估者-优化者

```mermaid
flowchart LR
    G[生成者：<br/>初稿] --> E{评估者：<br/>达标吗？}
    E -->|有问题| R[根据反馈<br/>修改]
    R --> E
    E -->|通过| Out[输出]
    E -->|达到轮数上限| Out
```

原文认为，当**评估标准清晰**、并且**迭代改进能带来可衡量的价值**时，这个模式效果很好——判断信号是：人类给出反馈后输出能否明显变好，以及 LLM 能否给出类似的反馈。文中的例子：文学翻译，评估者能指出译者遗漏的细微之处；以及复杂搜索，由评估者决定是否需要继续搜索。

设计要点：

- **明确的标准。** "好不好？"只会换来含糊的结论。"有 Recommendation 小节；每个要点都以引用结尾；只引用已知来源"才能得到可检查的结论。
- **结构化的结论。** 要求返回 `{"approved": bool, "issues": [...]}` 这样的 JSON，并在代码里解析。解析失败一律视为"未通过"。
- **独立的上下文。** 评审者不应继承生成者的推理过程。一个全新的评审者评判的是输出本身，而不是输出背后的来龙去脉。
- **混入确定性检查。** 凡是代码能检查的（schema、长度、链接是否可访问、测试是否通过），都应先用代码检查，或者直接用代码替代 LLM。

### 停止条件

每个循环都必须能停下来。同时使用多个条件：

| 条件 | 原因 |
|---|---|
| 评估者通过 | 正常退出 |
| 轮数上限（例如 3） | 严苛的评审者遇上固执的生成者，可能永远循环下去 |
| 没有进展（修改后与上一版几乎相同） | 再多轮也只是在烧 token |
| token 或时间预算 | 成本和延迟的硬上限 |

如果循环在未通过的情况下停止，要把这一点**明确告知**下游。在项目里，人工审核者会看到"evaluator NOT satisfied"以及未解决的问题——参见[人在回路](./human-in-the-loop)。

## 代码示例

以下代码片段嵌入自本阶段项目。编排者的主流程——规划、分派、合并、打磨、审批：

<<< @/../projects/06-research-assistant/orchestrator.py#research

用线程池并行分派。某个工作者崩溃只会变成一个失败结果，而不会拖垮整次运行；结果按计划顺序返回：

<<< @/../projects/06-research-assistant/orchestrator.py#dispatch

带三种停止条件的评估者-优化者循环：

<<< @/../projects/06-research-assistant/evaluator.py#refine

在项目里运行 `uv run python main.py --yes --strict`，可以看到评估者永不通过时，轮数上限如何让循环停下来。

## 常见误区

::: warning "编排者-工作者不过是多了几步的并行化"
区别在于谁来决定怎么拆。如果子任务由你的代码列出，那是分段；如果由模型针对每个输入决定，那才是编排者-工作者——随之而来的是各种必要的校验。
:::

::: warning "编排者应该把自己的全部上下文转发给工作者"
这会破坏上下文隔离，还会让 token 成倍增加。应该给工作者一份完整但*聚焦*的任务描述。
:::

::: warning "模型可以在同一段对话里给自己的作品打分"
在同一上下文里自我批评，容易被产生初稿的那套推理所锚定。用一次独立的、带明确标准的评估调用更可靠。
:::

::: warning "轮数越多，结果越好"
收益递减得很快，而且标准含糊的评审者可能让草稿原地打转。给轮数设上限，并跟踪分数是否真的在提高。
:::

## 讨论问题

- 在分派任何工作者之前，你会对编排者的计划做哪些校验？
- 你的评估者对 100% 的初稿都给了通过。这是好消息吗？你会怎么核实？
- 你的评估标准里，哪些可以用代码而不是 LLM 来检查？
- 达到轮数上限时，系统应该返回最后一稿、得分最高的一稿，还是什么都不返回？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Madaan et al., [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/abs/2303.17651)（2023）
- 动手实践：[`06-research-assistant`](/zh/projects/06-research-assistant)
