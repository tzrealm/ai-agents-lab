# Agent 自我进化

> **一句话总结**：不改模型权重，Agent 也能越用越好：把行之有效的流程沉淀成可复用的**技能**，记住**过往经历**，对失败进行**反思**并写下教训，或者针对某个指标**自动优化**提示词。这些方法改变的都是放进上下文的内容，而不是模型本身。所以它们成本低、容易回滚，但也容易坏掉。每一次自我修改都要经过评估把关，否则"学习"就会变成漂移。

## 背景与动机

一个全新的 Agent 会话会忘掉上一次学到的一切：重新摸索同一个变通办法，重犯同一个错误，重复问同一个澄清问题。微调可以解决这个问题（见 [Agent 训练](/zh/agents/agent-training)），但它慢、贵，而且需要大多数团队都没有的数据和基础设施。

更便宜的做法，是把 Agent **权重之外的状态**当成可以改进的对象：

| 改变什么 | 例子 | 存储形式 |
|---|---|---|
| 技能 / 流程 | "如何部署这个仓库" | 代码或说明文件 |
| 情景记忆（Episodic Memory） | "上次 staging 数据库是只读的" | 可检索的记录 |
| 反思 / 经验 | "提交前一定先跑 linter" | 简短的自然语言规则 |
| 提示词和示例 | 改写后的系统提示词、更好的 few-shot 示例 | 有版本的提示词文件 |

因为这些改进都存放在普通的文件和记录里，人可以阅读、比对差异、回滚。这是它相对于改权重最大的优势。

## 核心概念

### 自我改进循环

```mermaid
flowchart LR
    T[执行任务] --> F[获得反馈]
    F --> R[反思]
    R --> U[提出更新]
    U --> E{评估把关}
    E -->|更好| S[写入存储]
    E -->|更差| X[丢弃]
    S --> T
```

**评估把关**是自我改进和自我腐化的分界线。没有它，Agent 每跑一次就把自己当时的想法写下来，这些想法会越积越多。

### 技能库（Voyager）

[Voyager](https://arxiv.org/abs/2305.16291)（Wang et al., 2023）是一个 Minecraft 中的 Agent，由三部分组成：

1. **自动课程（Automatic Curriculum）**：提出新的探索目标。
2. **技能库（Skill Library）**：由可执行代码组成。某段程序完成了一件事，就把它存起来，之后的任务可以检索并组合使用。
3. **迭代式提示**：利用环境反馈、执行报错和自我验证来改进程序。

核心思想：技能一旦**通过验证**，就以可执行代码的形式存下来，不用每次重新推导。技能可以组合，于是 Agent 的能力不经训练就能持续增长。

今天的 harness 中也出现了同样的模式，叫作**技能（Skills）**：一个个装着说明和脚本的文件夹，Agent 按需加载（见[技能](/zh/agents/skills)）。Anthropic 的 Agent Skills 文章写道，希望未来让 Agent 能够自己"创建、编辑和评估"技能（原文："create, edit, and evaluate Skills on their own"）。也就是说，由 Agent 自己编写技能是明确的发展方向，但还不是已解决的问题。

### 情景记忆

把过往经历（任务、动作、结果）存下来，并检索相似的经历，Agent 就能复用有效做法。[ExpeL](https://arxiv.org/abs/2308.10144)（Zhao et al., 2023）在训练任务上收集经验，把它们提炼成自然语言的**洞见**，推理时同时调取洞见和成功轨迹，全程不更新权重。

设计问题和任何记忆系统一样（见 [Agentic RAG 与记忆](/zh/agents/agentic-rag-memory)和[上下文、状态与记忆](/zh/agents/context-state-memory)）：存什么、怎么检索、什么时候遗忘。

### 反思（Reflexion）

[Reflexion](https://arxiv.org/abs/2303.11366)（Shinn et al., 2023）通过"语言反馈"而不是梯度更新来强化 Agent。一次尝试失败后，Agent 用文字反思哪里出了问题，并把反思存入情景记忆缓冲区；下一次尝试会读取这些反思。论文报告它在编程（HumanEval）、决策和推理任务上都有大幅提升。

Reflexion 在有**可靠外部信号**时效果最好，比如单元测试、环境奖励或可精确匹配的答案。如果只有模型的自我评价，反思可能会强化错误的信念。这其实就是[规划、反思与循环](/zh/agents/planning-reflection-loops)中的评估-优化思路，只是扩展到了多次尝试之间。

### 自动提示词优化（DSPy、GEPA）

与其手工调提示词，不如针对指标**搜索**更好的提示词：

- [DSPy](https://arxiv.org/abs/2310.03714)（Khattab et al., 2023）把 LM 流水线表达为声明式模块，再用一个编译器（优化器）调整提示词和示例，使你给定的指标最大化。
- [GEPA](https://arxiv.org/abs/2507.19457)（Agrawal et al., 2025）让模型用自然语言反思执行轨迹并提出提示词修改，同时维护一组帕累托前沿上的候选。作者报告，在他们的任务上它优于基于 GRPO 的强化学习，所需 rollout 少得多。

两者都需要同样三样东西：一组**训练样例**、一个**指标**，以及一个用来检验提升能否泛化的**留出集**。

### 几种方法对比

| 方法 | 学到什么 | 需要什么反馈 | 主要风险 |
|---|---|---|---|
| 技能库 | 可复用的流程 / 代码 | 可验证的成功 | 技能库膨胀，技能过时或有错 |
| 情景记忆 | 具体的历史案例 | 每次经历的结果 | 检索到不相关或误导性的案例 |
| 反思 | 用文字表达的教训 | 最好是外部信号 | 自我确认的错误信念 |
| 提示词优化 | 更好的指令和示例 | 指标 + 数据集 | 对评估集过拟合 |
| 微调（作对比） | 权重 | 大量数据或奖励 | 成本高，回归问题无法 diff |

### 防止漂移和回归

自我修改的状态，就是一次由非人类作者做出的生产变更。要像对待生产变更一样对待它：

- **一切都要有版本**：技能、记忆和提示词存放在有历史记录的文件或表中，可以 diff、可以回滚。
- **用评估把关**：提议的变更必须在回归测试集上胜过（至少持平）当前版本，才能提交（见[评估驱动开发](/zh/agents/eval-driven-development)）。
- **留出数据**：在一组数据上优化，在另一组上验收。
- **记录来源**：记下每条记忆或技能是哪次运行产生的。出问题时，能找到并清除那次运行写入的内容。
- **高影响的变更需人工审核**：会执行代码或涉及权限的新技能，应该经人批准。
- **警惕投毒**：从不可信输入（网页、用户内容）中学到的东西，可能把注入的指令带进以后的每次运行（见[安全](/zh/agents/security)）。
- **定期修剪**：让记忆过期、合并重复项，删除从不使用或总是失败的技能。

## 代码示例

一个最小的"先反思、再把关"的经验文件更新。`run_task`、`reflect` 和 `evaluate` 都是占位符。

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
这些方法中，权重从未改变。改进的是模型收到的上下文：技能、记忆和提示词。换一个模型，其中一部分状态可能就失效了。
:::

::: warning "记忆越多越好"
未经筛选的记忆会带来噪声和成本，还可能误导模型。一条错误的教训如果每次都被调出来，还不如没有。要整理、去重、设置过期。
:::

::: warning "反思能自己纠正错误"
没有外部信号时，模型可能一路反思到一个自信的错误答案。反思会放大你给它的反馈，不论好坏。
:::

## 讨论问题

- Agent 在保存一个新技能前，需要什么证据：成功一次、成功多次，还是通过一项测试？
- 你会如何发现一条已存储的记忆已经过时（比如某个 API 变了）？
- 如果自动提示词优化让评估分数提高了 10%，你怎么确认它不只是对评估集过拟合？
- 哪些自我修改应当始终需要人工批准？

## 参考资料

- Wang et al., [Voyager: An Open-Ended Embodied Agent with Large Language Models](https://arxiv.org/abs/2305.16291) (2023)
- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366) (2023)
- Zhao et al., [ExpeL: LLM Agents Are Experiential Learners](https://arxiv.org/abs/2308.10144) (2023)
- Khattab et al., [DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines](https://arxiv.org/abs/2310.03714) (2023)
- Agrawal et al., [GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning](https://arxiv.org/abs/2507.19457) (2025)
- Anthropic, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills) (2025)
