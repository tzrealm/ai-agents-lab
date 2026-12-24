# Agent 自我进化

> **一句话总结**：不改模型权重，Agent 也能越用越好：把好用的流程存成可复用的**技能**，记住**过去的经历**，**反思**失败并写下教训，或者针对某个指标**自动优化**提示词。这些方法改的都是放进上下文的内容，不是模型本身。所以它们成本低、容易撤销，但也容易改坏。每一次自我修改都要先通过评估，否则"学习"就会越学越偏。

## 背景与动机

每次新开会话，Agent 都会忘掉上一次学到的一切：重新摸索同一个解决办法，犯同样的错，再问一遍同样的问题。微调可以解决这个问题（见 [Agent 训练](/zh/agents/agent-training)），但它慢、贵，而且需要大多数团队都没有的数据和基础设施。

更便宜的做法，是改进 Agent **权重之外的状态**：

| 改变什么 | 例子 | 存储形式 |
|---|---|---|
| 技能 / 流程 | "如何部署这个仓库" | 代码或说明文件 |
| 情景记忆（Episodic Memory） | "上次 staging 数据库是只读的" | 可检索的记录 |
| 反思 / 经验 | "提交前一定先跑 linter" | 简短的自然语言规则 |
| 提示词和示例 | 改写后的系统提示词、更好的 few-shot 示例 | 有版本的提示词文件 |

因为这些改进都存放在普通的文件和记录里，人可以直接阅读、对比改动、回滚。这是它比改权重最大的优势。

## 核心概念

### 自我改进循环

```mermaid
flowchart LR
    T[执行任务] --> F[获得反馈]
    F --> R[反思]
    R --> U[提出修改]
    U --> E{评估把关}
    E -->|更好| S[写入存储]
    E -->|更差| X[丢弃]
    S --> T
```

有没有**评估把关**，决定了 Agent 是越改越好还是越改越差。没有这一步，Agent 每跑一次就把自己当时的看法写下来，不管对不对，都会越积越多。

### 技能库（Voyager）

[Voyager](https://arxiv.org/abs/2305.16291)（Wang et al., 2023）是一个玩 Minecraft 的 Agent，由三部分组成：

1. **自动课程（Automatic Curriculum）**：提出新的探索目标。
2. **技能库（Skill Library）**：由可执行代码组成。某段程序完成了一件事，就把它存起来，以后的任务可以找出来组合使用。
3. **迭代式提示**：利用环境反馈、执行报错和自我验证来改进程序。

核心思想：技能一旦**通过验证**，就以可执行代码的形式存下来，不用每次重新想一遍。技能可以组合，所以不用重新训练，Agent 也能越来越能干。

今天的 Harness 里也有同样的做法，叫 **Skills**：一个个装着说明和脚本的文件夹，Agent 需要时才加载（见 [Skills](/zh/agents/skills)）。Anthropic 的 Agent Skills 文章写道，希望让 Agent 能够自己"创建、编辑和评估"技能（原文："create, edit, and evaluate Skills on their own"）。也就是说，让 Agent 自己写技能是他们明确提出的方向，但这个问题还没有解决。

### 情景记忆

把过去的经历（任务、动作、结果）存下来，遇到相似的任务时再找出来，Agent 就能沿用之前有效的做法。[ExpeL](https://arxiv.org/abs/2308.10144)（Zhao et al., 2023）在训练任务上收集经验，用自然语言总结成**经验教训（insights）**，推理时把这些经验和成功的执行轨迹一起取出来用，全程不更新权重。

要考虑的设计问题和其他记忆系统一样（见 [Agentic RAG 与记忆](/zh/agents/agentic-rag-memory)和[上下文、状态与记忆](/zh/agents/context-state-memory)）：存什么、怎么检索、什么时候遗忘。

### 反思（Reflexion）

[Reflexion](https://arxiv.org/abs/2303.11366)（Shinn et al., 2023）用"语言反馈"代替梯度更新来改进 Agent。一次尝试失败后，Agent 用文字写下哪里出了问题，存进情景记忆；下一次尝试时先读这些反思。论文报告，它在编程（HumanEval）、决策和推理任务上都有大幅提升。

Reflexion 在有**可靠外部信号**时效果最好，比如单元测试、环境给的奖励，或者能精确比对的答案。如果只有模型的自我评价，反思可能会让它更相信错误的结论。这其实就是[规划、反思与循环](/zh/agents/planning-reflection-loops)中的评估者-优化者思路，只是用在了多次尝试之间。

### 自动提示词优化（DSPy、GEPA）

除了手工调提示词，还可以定一个指标，让程序自动**搜索**更好的提示词：

- [DSPy](https://arxiv.org/abs/2310.03714)（Khattab et al., 2023）用声明式模块描述 LM 流水线（只写要做什么，不写具体提示词），再由一个编译器（优化器）调整提示词和示例，让你给定的指标尽可能高。
- [GEPA](https://arxiv.org/abs/2507.19457)（Agrawal et al., 2025）让模型用自然语言反思执行过程的追踪记录，提出提示词修改，同时保留一组位于帕累托前沿（Pareto frontier）上的候选，也就是各有所长、谁也不能完全胜过谁的版本。作者报告，在他们的任务上，它的效果好于基于 GRPO 的强化学习，需要的 rollout（完整试跑）次数也少得多。

两者都需要三样东西：一组**训练样例**、一个**指标**，以及一个**留出集**（held-out set，不参与优化的数据），用来检查换一批数据后提升是否还在。

### 几种方法对比

| 方法 | 学到什么 | 需要什么反馈 | 主要风险 |
|---|---|---|---|
| 技能库 | 可复用的流程 / 代码 | 能验证确实成功了 | 技能越存越多，有的过时或有错 |
| 情景记忆 | 过去的具体案例 | 每次经历的结果 | 检索到不相关或会误导的案例 |
| 反思 | 用文字表达的教训 | 最好是外部信号 | 自己认定了错误的结论 |
| 提示词优化 | 更好的指令和示例 | 指标 + 数据集 | 对评估集过拟合 |
| 微调（作对比） | 权重 | 大量数据或奖励 | 成本高，效果变差时没法用 diff 找原因 |

### 防止越改越偏、越改越差

Agent 修改自己的状态，就等于改动生产环境，只不过动手的不是人。所以要按生产变更的标准来管：

- **一切都要有版本**：技能、记忆和提示词都放在有历史记录的文件或表里，方便 diff 和回滚。
- **用评估把关**：修改在回归测试集上的表现必须好于当前版本（至少持平），才能提交（见[评估驱动开发](/zh/agents/eval-driven-development)）。
- **留出数据**：在一组数据上优化，在另一组上验收。
- **记录来源**：记下每条记忆或技能是哪次运行产生的。出问题时，能找到并清除那次运行写入的内容。
- **影响大的变更要人工审核**：会执行代码或涉及权限的新技能，应该由人批准。
- **警惕投毒**：从不可信的输入（网页、用户内容）里学到的东西，可能会把别人注入的指令带进以后的运行（见[安全](/zh/agents/security)）。
- **定期清理**：让旧记忆过期，合并重复的内容，删除从来不用或总是失败的技能。

## 代码示例

一个最简单的例子：先反思，通过评估后再更新经验文件。`run_task`、`reflect` 和 `evaluate` 都是占位符。

```python
def maybe_learn(task, lessons, run_task, reflect, evaluate, eval_set):
    result = run_task(task, lessons)
    if result.success:
        return lessons                                   # nothing to learn

    # Ask the model for one short, general lesson from this failure
    new_lesson = reflect(task, result.trace)
    candidate = lessons + [new_lesson]

    # Gate: the new lesson set must not regress on held-out cases
    baseline = evaluate(lessons, eval_set)
    score = evaluate(candidate, eval_set)
    if score >= baseline:
        return candidate                                 # commit (version it in practice)
    return lessons                                       # discard
```

## 常见误区

::: warning "自我改进就是模型在学习"
这些方法都不改权重，改进的是模型收到的上下文：技能、记忆和提示词。换一个模型，其中一部分可能就不管用了。
:::

::: warning "记忆越多越好"
记忆不加筛选，会带来干扰、增加成本，还可能误导模型。如果每次都读到一条错误的教训，还不如没有。要整理、去重，并设置过期时间。
:::

::: warning "反思能自己纠正错误"
没有外部信号时，模型可能越反思越确信一个错误答案。反思会放大你给它的反馈，不论好坏。
:::

## 讨论问题

- Agent 在保存一个新技能前，需要什么证据：成功一次、成功多次，还是通过一项测试？
- 你会如何发现一条已存储的记忆已经过时（比如某个 API 变了）？
- 如果自动提示词优化让评估分数提高了 10%，你怎么确认它不只是对评估集过拟合？
- 哪些自我修改必须每次都由人批准？

## 参考资料

- Wang et al., [Voyager: An Open-Ended Embodied Agent with Large Language Models](https://arxiv.org/abs/2305.16291) (2023)
- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366) (2023)
- Zhao et al., [ExpeL: LLM Agents Are Experiential Learners](https://arxiv.org/abs/2308.10144) (2023)
- Khattab et al., [DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines](https://arxiv.org/abs/2310.03714) (2023)
- Agrawal et al., [GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning](https://arxiv.org/abs/2507.19457) (2025)
- Anthropic, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills) (2025)
