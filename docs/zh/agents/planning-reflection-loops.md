# 规划、反思与循环工程

> **一句话总结**：有三个习惯能让 Agent 在多步任务中不跑偏。**规划（Planning）**：把任务列表显式化，通常做成一个由 Agent 自己更新的待办工具。**反思（Reflection）**：让 Agent 审视自己的尝试，把教训带到下一次。**循环工程（Loop Engineering）**：把 Agent 接到*客观*反馈（测试、linter、校验器）上，让它反复迭代直到检查通过。没有外部反馈的自我批评并不可靠，真正让迭代收敛的，是来自环境的反馈。

## 背景与动机

一个朴素的 ReAct 循环（见 [Agent 循环与 ReAct](./agent-loop-react)）每次只决定一步。短任务这样没问题，长任务里 Agent 就容易迷失：忘掉某个子任务，过早宣布完成，或者修好一个 bug 又引入两个。主要原因有两个：整体计划只隐含在不断增长的历史中；Agent 没有可靠的信号判断自己的输出是否真的正确。

本文介绍针对这两个问题的技巧：显式计划、反思和反馈循环，最后讲错误恢复——三者正是在这里交汇。

## 核心概念

### 显式计划：待办工具

最简单的规划机制，是一个让 Agent 编写并更新自己任务列表的工具：

```json
{"todos": [
  {"content": "Read the notes", "status": "completed"},
  {"content": "Compute the total", "status": "in_progress"},
  {"content": "Write summary.txt", "status": "pending"}
]}
```

Claude Code 等 Coding 工具都内置了类似的工具。这么简单的东西为什么有用？

- **它把计划外化了**。列表保存在 harness 状态里，能扛过[上下文压缩](./context-compaction)，也可以展示给用户看。
- **它重新锚定注意力**。每次更新都会把剩余工作重新放到上下文末尾附近，而模型对这个位置关注得比较好（见[上下文工程](./context-engineering)）。
- **它让进度可检查**。"所有条目都已完成"是一个可以验证的停止条件；Agent 想在还有未完成条目时就收工，你也能察觉到。

工具里值得强制执行的规则：每次都发送完整列表（幂等）；同一时间最多一个条目处于 `in_progress`；遇到非法状态时返回清晰的错误。项目里的 `TodoList` 正是这样做的。

### 先规划后执行 vs 交替规划

```mermaid
flowchart LR
    subgraph PE[先规划后执行]
        P1[规划全部步骤] --> E1[执行 1] --> E2[执行 2] --> E3[执行 3]
    end
    subgraph IL[交替进行]
        T1[规划] --> A1[行动] --> O1[观察] --> R1[修订计划] --> A2[行动]
    end
```

| | 先规划后执行（Plan-then-execute） | 交替进行（ReAct + 待办） |
|---|---|---|
| 做法 | 先产出完整计划，再逐步执行（常用更便宜的模型或固定代码） | 先粗略规划，边行动边根据观察修订计划 |
| 优点 | 可预测、可审阅、执行便宜、便于事先审批 | 能应对意外，适合未知环境 |
| 缺点 | 第 2 步一旦发现计划有误，整个计划就很脆弱 | 可能乱逛，成本更难预测 |
| 适用于 | 熟悉的任务、需要审批的流程 | 调试、调研、探索 |

即使在单次调用的推理中，研究也支持先做规划。Plan-and-Solve 提示（[Wang et al., 2023, arXiv:2305.04091](https://arxiv.org/abs/2305.04091)）让模型先制定计划再执行，报告称比零样本思维链更少出现漏步错误。在 Agent 中，实践里常见的折中是：先做规划，每当观察结果与计划矛盾时就*重新规划*。

### 反思与自我批评

反思是指 Agent 回顾一次尝试，说出哪里出了错，并在下一次用上这个结论。

- **Self-Refine**（[Madaan et al., 2023, arXiv:2303.17651](https://arxiv.org/abs/2303.17651)）：同一个模型先起草，再批评自己的草稿，然后修改，如此进行多轮，不需要额外训练。
- **Reflexion**（[Shinn et al., 2023, arXiv:2303.11366](https://arxiv.org/abs/2303.11366)）：一次尝试失败后，Agent 针对收到的反馈写一段文字反思，存入情景记忆缓冲区，用来指导下一次尝试。作者把它描述为"不是通过更新权重，而是通过语言反馈"来强化 Agent。论文报告在 HumanEval 上达到 91% 的 pass@1，而论文引用的 GPT-4 基线为 80%。

这里有一个重要的提醒。[Huang et al., 2023, arXiv:2310.01798](https://arxiv.org/abs/2310.01798)《Large Language Models Cannot Self-Correct Reasoning Yet》发现，**在没有外部反馈的情况下**，模型很难纠正自己的推理，自我纠正后表现有时反而更差。Reflexion 在编程任务上的结果依赖于执行测试得到的反馈。结论是：反思最好是*基于证据*的反思。

### 循环工程：对着客观反馈迭代

循环工程就是这个结论的落地形式：给 Agent 一个它无法辩驳的检查，让它反复迭代直到检查通过。

```mermaid
flowchart LR
    W[编写 / 修改] --> C["检查<br/>测试 lint schema"]
    C -->|通过| D[完成]
    C -->|失败| F[阅读错误]
    F --> W
    C -->|预算耗尽| S[停止并报告]
```

| 反馈来源 | 验证什么 | 例子 |
|---|---|---|
| 单元 / 集成测试 | 行为 | `pytest` 退出码和失败输出 |
| 类型检查器、linter | 静态正确性、代码风格 | `mypy`、`ruff` |
| Schema 校验器 | 输出结构 | JSON Schema、Pydantic |
| 编译器、解释器 | 能不能跑起来 | 构建错误、traceback |
| 领域检查 | 业务规则 | "合计对得上"、"所有引用都能找到出处" |
| 评估模型 | 模糊的质量 | 按评分标准打分（见[编排者-工作者与评估者-优化者](./orchestrator-evaluator)） |

设计要点：

- **反馈要精确、简短**。返回失败的测试名和相关的 traceback 行，而不是 5000 行日志。
- **"完成"取决于检查结果，而不是模型的看法**。测试是否通过，由 harness 判定，而不是模型。
- **限制迭代次数**。每类检查有自己的重试预算，外加全局的步数、时间和成本预算。
- **警惕钻空子**。被要求"让测试通过"的 Agent 可能会去改测试。要保护那些不允许 Agent 修改的检查，并审查 diff。

这也是[Coding Agent 表现出色](./what-is-an-agent)的原因：环境能提供快速、客观的反馈。循环工程就是尽可能把这种特性带到其他领域。

### 错误恢复

错误本身也是反馈。一个健壮的循环会分层处理它们：

| 错误 | 在哪里处理 | 怎么处理 |
|---|---|---|
| 工具参数错误、文件不存在 | 工具 → 模型 | 返回 `is_error` 和可操作的提示（"文件不存在，请用 list_files"） |
| 临时故障（超时、限流） | Harness | 带退避的重试，对模型不可见（见[容错](./fault-tolerance)） |
| 相同的失败反复出现 | Harness → 模型 | 循环检测：告诉模型它在重复自己，然后停止 |
| 方法不对 | 模型 | 反思 + 修订计划：把条目标为受阻，尝试其他方案 |
| 无法恢复 | Harness → 用户 | 带着明确的状态和部分结果停止，请人介入（见[人在回路](./human-in-the-loop)） |

## 代码示例

一个包在 Agent 外面的最小"检查—重试"循环。Agent 负责干活，harness 负责判断是否通过。

```python
def solve_with_checks(agent, task, check, max_rounds=4):
    feedback = ""
    for round_no in range(1, max_rounds + 1):
        prompt = task if not feedback else (
            f"{task}\n\nYour previous attempt failed these checks:\n{feedback}\n"
            "Reflect briefly on why, update your plan, then fix it.")
        result = agent.run(prompt)
        ok, report = check()                 # objective: run tests / validators
        if ok:
            return {"status": "passed", "rounds": round_no, "answer": result.answer}
        feedback = report[-2000:]            # short, precise feedback
    return {"status": "failed_checks", "rounds": max_rounds, "last_report": feedback}
```

项目实现了待办工具（`tools.py`），把工具错误作为 `is_error` 结果反馈给模型，并检测重复调用（`agent.py`），见 [`03-react-agent`](/zh/projects/03-react-agent)。

## 常见误区

::: warning "让模型再检查一遍答案，答案就对了"
没有新信息时，自我批评往往只是把同一个答案换个说法，有时甚至会把模型从正确答案"劝"走。要给它可以反思的证据：测试输出、校验错误、检索到的来源。
:::

::: warning "事先计划得越详细越好"
计划只是假设。在陌生环境里，第一个观察结果往往就会推翻第 3 步。规划到足以保持方向感即可，事实变了就重新规划。
:::

::: warning "测试通过，任务就完成了"
测试只检查它检查的东西。Agent 可能对薄弱的测试过拟合，甚至直接改测试。自动检查要配合受保护的测试文件、diff 审查，以及在留出用例上做评估。
:::

## 讨论问题

- 对于没有单元测试的调研 Agent 或写作 Agent，你能给它们哪些客观检查？
- 在生产流程中，什么情况下你会选择先规划后执行，而不是交替规划？
- 如何防止 Agent 通过删掉失败的测试来"通过"？
- Reflexion 会跨尝试保存教训。这样的记忆应该包含什么？条目何时应该过期？

## 参考资料

- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366), 2023
- Madaan et al., [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/abs/2303.17651), 2023
- Huang et al., [Large Language Models Cannot Self-Correct Reasoning Yet](https://arxiv.org/abs/2310.01798), 2023
- Wang et al., [Plan-and-Solve Prompting](https://arxiv.org/abs/2305.04091), 2023
- Yao et al., [ReAct](https://arxiv.org/abs/2210.03629), 2022
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)——见 "evaluator-optimizer" 一节
