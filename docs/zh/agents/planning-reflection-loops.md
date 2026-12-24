# 规划、反思与循环工程

> **一句话总结**：有三个习惯能让 Agent 在多步任务中不跑偏。**规划（Planning）**：把任务列表明确写出来，通常做成一个待办工具，由 Agent 自己更新。**反思（Reflection）**：让 Agent 回头检查自己的做法，把教训带到下一次。**循环工程（Loop Engineering）**：给 Agent 提供*客观*反馈（测试、linter、校验器），让它反复修改，直到检查通过。没有外部反馈，只靠自我批评并不可靠；要让结果越改越好，靠的是来自环境的反馈。

## 背景与动机

最基本的 ReAct 循环（见 [Agent 循环与 ReAct](./agent-loop-react)）每次只决定一步。短任务这样没问题，任务一长，Agent 就容易乱了头绪：忘掉某个子任务，过早宣布完成，或者修好一个 bug 又引入两个。主要原因有两个：整体计划没有单独写出来，只零散地藏在越来越长的历史里；Agent 也没有可靠的依据来判断自己的输出对不对。

本文介绍针对这两个问题的技巧：显式计划、反思和反馈循环。最后讲错误恢复，这三种技巧在那里都会用到。

## 核心概念

### 显式计划：待办工具

最简单的规划方法，是给 Agent 一个工具，让它自己写任务列表并随时更新：

```json
{"todos": [
  {"content": "Read the notes", "status": "completed"},
  {"content": "Compute the total", "status": "in_progress"},
  {"content": "Write summary.txt", "status": "pending"}
]}
```

Claude Code 等编程 Harness 都内置了类似的工具。这么简单的东西为什么有用？

- **计划有了单独存放的地方**。列表保存在 Harness 状态里，[上下文压缩](./context-compaction)之后也不会丢，还可以展示给用户看。
- **提醒模型还剩什么没做**。每次更新都会把剩余工作重新放到上下文末尾附近，而模型对这个位置比较敏感（见[上下文工程](./context-engineering)）。
- **进度可以检查**。"所有条目都已完成"是一个可以验证的停止条件；如果还有条目没完成，Agent 就想结束，你也能发现。

工具里最好强制执行这几条规则：每次都发送完整列表（这样操作是幂等的，重复执行结果也一样）；同一时间最多一个条目处于 `in_progress`；遇到非法状态时返回清晰的错误。项目里的 `TodoList` 正是这样做的。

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
| 做法 | 先产出完整计划，再逐步执行（常用更便宜的模型或固定代码） | 先粗略规划，再边做边根据观察结果修改计划 |
| 优点 | 可预测、方便审查、执行成本低、便于事先审批 | 能应对意外，适合不熟悉的环境 |
| 缺点 | 不够灵活，如果做到第 2 步才发现计划有误，就很难继续 | 可能走弯路，成本更难预测 |
| 适用于 | 熟悉的任务、需要审批的流程 | 调试、调研、探索 |

研究表明，即使只调用一次模型做推理，先做规划也有帮助。Plan-and-Solve 提示（[Wang et al., 2023, arXiv:2305.04091](https://arxiv.org/abs/2305.04091)）让模型先制定计划再执行，论文报告说，和零样本思维链（不给示例，直接让模型一步步推理）相比，漏掉步骤的错误更少。在 Agent 中，常见的折中做法是：先做规划，一旦观察结果和计划对不上，就*重新规划*。

### 反思与自我批评

反思是指 Agent 回头看自己上一次的做法，说清楚哪里错了，下次就用上这个教训。

- **Self-Refine**（[Madaan et al., 2023, arXiv:2303.17651](https://arxiv.org/abs/2303.17651)）：同一个模型先写草稿，再给自己的草稿挑毛病，然后修改，这样重复几轮，不需要额外训练。
- **Reflexion**（[Shinn et al., 2023, arXiv:2303.11366](https://arxiv.org/abs/2303.11366)）：一次尝试失败后，Agent 根据收到的反馈写一段反思，存进情景记忆（保存过往经历的记忆），用来指导下一次尝试。作者说，这种方法强化 Agent 时，"不是更新权重，而是通过语言反馈"。论文报告，它在 HumanEval 上的 pass@1（一次通过率）达到 91%，而论文引用的 GPT-4 基线为 80%。

不过有一点要特别注意。[Huang et al., 2023, arXiv:2310.01798](https://arxiv.org/abs/2310.01798)《Large Language Models Cannot Self-Correct Reasoning Yet》发现，**在没有外部反馈的情况下**，模型很难纠正自己的推理，自我纠正后表现有时反而更差。Reflexion 能在编程任务上取得好成绩，靠的也是运行测试得到的反馈。所以，反思*要有证据*，效果才最好。

### 循环工程：根据客观反馈反复修改

循环工程就是把这个结论用到实践中：给 Agent 一个客观的检查，通没通过一清二楚，让它反复修改，直到检查通过。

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
| 单元 / 集成测试 | 行为是否正确 | `pytest` 退出码和失败输出 |
| 类型检查器、linter | 不运行代码就能发现的错误、代码风格 | `mypy`、`ruff` |
| Schema 校验器 | 输出结构 | JSON Schema、Pydantic |
| 编译器、解释器 | 能不能跑起来 | 构建错误、traceback |
| 领域检查 | 业务规则 | "合计对得上"、"所有引用都能找到出处" |
| 评审模型 | 难以量化的质量 | 按评分标准打分（见[编排者-执行者与评估者-优化者](./orchestrator-evaluator)） |

设计要点：

- **反馈要精确、简短**。返回失败的测试名和相关的 traceback 行，而不是 5000 行日志。
- **"完成"取决于检查结果，而不是模型的看法**。测试是否通过，由 Harness 判定，而不是模型。
- **限制重复次数**。每项检查单独设重试上限，再加上全局的步数、时间和成本预算。
- **防止钻空子**。为了让测试通过，Agent 可能会直接去改测试。不允许 Agent 修改的检查要保护起来，还要审查 diff。

[编程 Agent 效果好](./what-is-an-agent)也是这个原因：环境能提供快速、客观的反馈。循环工程就是想办法让其他领域也有这样的反馈。

### 错误恢复

错误也是反馈。可靠的循环会把错误分成几层来处理：

| 错误 | 在哪里处理 | 怎么处理 |
|---|---|---|
| 工具参数错误、文件不存在 | 工具 → 模型 | 返回 `is_error`，并告诉模型该怎么做（"文件不存在，请用 list_files"） |
| 临时故障（超时、限流） | Harness | 重试，每次间隔逐渐拉长（即退避），不用让模型知道（见[容错](./fault-tolerance)） |
| 相同的失败反复出现 | Harness → 模型 | 循环检测：先告诉模型它在重复同样的操作，还不改就停止 |
| 方法不对 | 模型 | 反思 + 修改计划：把条目标为受阻，换个方案试试 |
| 无法恢复 | Harness → 用户 | 停止，返回明确的状态和已完成的部分结果，请人来处理（见[人工介入](./human-in-the-loop)） |

## 代码示例

在 Agent 外面加一个最简单的"检查—重试"循环。Agent 负责干活，Harness 负责判断是否通过。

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
没有新信息时，自我批评往往只是把同一个答案换个说法，有时甚至会把对的答案改错。要给它提供反思的依据：测试输出、校验错误、检索到的资料。
:::

::: warning "事先计划得越详细越好"
计划只是假设。在不熟悉的环境里，拿到第一个观察结果，往往就发现第 3 步行不通了。计划只要能保证方向不乱就够了，情况变了就重新规划。
:::

::: warning "测试通过，任务就完成了"
测试只能发现它覆盖到的问题。如果测试不够严格，Agent 可能只顾着让测试通过，甚至直接改测试。除了自动检查，还要保护测试文件、审查 diff，并用 Agent 没见过的用例做评估。
:::

## 讨论问题

- 对于没有单元测试的调研 Agent 或写作 Agent，你能给它们哪些客观检查？
- 在生产流程中，什么情况下你会选择先规划后执行，而不是交替规划？
- 如何防止 Agent 通过删掉失败的测试来"通过"？
- Reflexion 会把每次尝试的教训保存下来，供后面使用。这样的记忆应该包含什么？什么时候应该过期？

## 参考资料

- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366), 2023
- Madaan et al., [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/abs/2303.17651), 2023
- Huang et al., [Large Language Models Cannot Self-Correct Reasoning Yet](https://arxiv.org/abs/2310.01798), 2023
- Wang et al., [Plan-and-Solve Prompting](https://arxiv.org/abs/2305.04091), 2023
- Yao et al., [ReAct](https://arxiv.org/abs/2210.03629), 2022
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)——见 "evaluator-optimizer" 一节
