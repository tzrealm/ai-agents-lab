# 人工介入

> **一句话总结**：人工介入（Human-in-the-Loop，HITL）指 Agent **在选定的地方暂停**，让人来批准、修改、拒绝或回答问题，然后再继续。它由几部分组成：高风险操作前的**审批**（Approval Gate）、保存状态并稍后恢复的**中断**（Interrupt）、保证暂停不丢状态的**检查点**（Checkpoint），以及决定什么时候找人的**升级**（Escalation，即转交人工）规则，通常看置信度或风险。好的人工介入次数少、时机准，并且正好给审核者看做决定需要的信息。

## 背景与动机

[为什么 Agent Demo 一上线就不稳定](./why-demos-break)列出了各种风险：错误累积、无法撤销的操作、提示词注入。评估和沙箱能降低这些风险，但有些决定不应该完全自动化，比如转账、给客户发邮件、删除数据、合并到生产环境、以某人的名义发布报告。

Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 提到，Agent 可以在检查点或遇到阻碍时暂停，等待人的反馈；设置停止条件（如最大迭代次数）也有助于保持控制。问题不在于*要不要*让人参与，而在于**在哪里**、**多频繁**，以及**提供什么信息**。

## 核心概念

### 人可以在哪些地方介入

```mermaid
flowchart LR
    P[计划] --> H1{批准<br/>计划？}
    H1 -->|是| A[执行]
    H1 -->|修改| P
    A --> H2{高风险<br/>操作？}
    H2 -->|是| H3[询问人]
    H2 -->|否| D[继续]
    H3 -->|批准| D
    H3 -->|拒绝| P
    D --> H4{最终<br/>审核}
    H4 --> Out[发布]
```

| 机制 | 发生什么 | 典型用途 |
|---|---|---|
| **审批** | 在某个操作前停下，直到有人说"是"或"否" | Shell 命令、支付、发邮件、发布 |
| **编辑 / 审阅** | 人修改 Agent 提出的操作或内容，然后继续 | 工具参数、草稿、计划 |
| **澄清问题** | Agent 询问缺失的信息 | 含糊的请求 |
| **升级** | Agent 处理不了时转交给人 | 置信度低、规定没讲清楚的特殊情况、反复失败 |
| **用户中断** | 人在任务中途叫停 Agent，或让它换个方向 | Agent 跑偏了（参见[会话与中断](./sessions-interrupts)） |

### 中断与检查点

一次暂停可能持续几秒，也可能持续几天，期间 Agent 的进程可能已经重启。所以"等人回复"实际上意味着：

1. 把状态（消息、计划、待执行操作）**存为检查点**，写入持久化存储。
2. 通过 UI、聊天消息或工单，向人**发出请求**。
3. 拿到人的答复后，从检查点**恢复**。

[LangGraph](./langgraph) 是个很好的例子。它的[中断（interrupts）](https://docs.langchain.com/oss/python/langgraph/interrupts)是这样工作的：

- 在节点中调用 `interrupt(value)` 会暂停图的执行，并通过**检查点保存器**（checkpointer）保存状态；这个值会放在 `__interrupt__` 里返回给调用者。
- 配置中的 **thread id** 用来标识要恢复哪份保存的状态。
- 用同一个 thread id 和 `Command(resume=...)` 再次调用图即可恢复；这个值会成为 `interrupt()` 的返回值。
- 恢复时，节点会**从头重新执行**，所以 `interrupt()` 之前的代码会再跑一遍。中断之前的副作用必须是幂等的（重复执行，结果也一样），或者把它们放到中断之后。

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command

class State(TypedDict):
    approved: bool

def approval(state: State):
    decision = interrupt("Approve this action?")  # pauses here
    return {"approved": decision}                 # gets the resume value

builder = StateGraph(State)
builder.add_node("approval", approval)
builder.add_edge(START, "approval")
builder.add_edge("approval", END)
graph = builder.compile(checkpointer=InMemorySaver())

config = {"configurable": {"thread_id": "1"}}
result = graph.invoke({"approved": False}, config)
print(result["__interrupt__"])                     # pending interrupt payload
final = graph.invoke(Command(resume=True), config)
print(final["approved"])                           # True
```

文档还提醒：不要用不指定异常类型的 `try/except` 包住 `interrupt()`（它靠抛出异常来工作），也不要在两次运行之间调整 interrupt 调用的顺序，因为恢复值是按位置匹配的。

### 何时询问：风险与置信度

每一步都询问，会让人养成不看内容就点"批准"的习惯。要不要问，**对每种操作**看风险，**对每个具体情况**看置信度：

| | 低风险（读取、搜索、起草） | 高风险（写入、发送、支付、删除） |
|---|---|---|
| **高置信度** | 直接执行 | 询问，或在严格限制内执行（金额上限、白名单） |
| **低置信度** | 执行，并在最终审核中标记 | 一律询问，或升级 |

"置信度"必须来自你信得过的信号，不能只听模型自己说"我有 95% 的把握"。更好的信号包括：评估者按明确标准给出的结论、测试是否通过、多次采样是否一致、检索分数、用以往转人工的案例训练的分类器，或者简单规则（新的收件人、金额超过阈值、第一次改动这个文件）。要用真实结果来校准阈值，参见[评估 Agent](./evaluating-agents)。

**升级**是把整件事转交给人：如果试了 N 次仍然失败、遇到规定没讲清楚的特殊情况，或用户要求人工处理，就转给人，并附上摘要，说明已经试过什么，让接手的人不用从头开始。

### 怎样设计审核界面

审核请求好不好，要看它展示了什么：

- **具体的操作**，不要转述：命令、diff、邮件正文、金额和收款人。
- **原因**：Agent 的简短理由和证据（来源、测试结果）。
- **不确定的地方**：未解决的问题、评估者的反对意见、Agent 无法核实的内容。
- **影响范围**：能不能撤销、会影响到谁。
- **清楚的选项**：批准、修改、拒绝并附上意见，还要说明选了之后会发生什么。
- **批量处理**：同类的低风险审批可以合并处理；高风险的绝不合并。
- **审计日志**：谁在什么时候批准了什么。

工具调用的审批模式可以参考 Claude Code 和 Codex CLI 的做法，见[权限与沙箱](./permissions-sandboxing)。

## 代码示例

本阶段的项目在"发布"报告之前设了一次审批。审批 Hook 会收到草稿、来源、评估者跑了几轮、评估者是否满意，以及所有未解决的问题：

<<< @/../projects/06-research-assistant/approval.py#console

测试中改为传入 `auto_approve` 或 `auto_deny`，所以整条流水线可以离线运行；报告被拒绝时会保留草稿，但不会设置 `final`。评估者可能到了轮数上限还没通过就停下，所以系统会明确告诉审核者，什么时候需要看得更仔细。

## 常见误区

::: warning "审批越多越安全"
人真的会审批疲劳：提示太多，就会一律点批准。只给少数真正重要的操作设审批，其余的在限制范围内自动执行。
:::

::: warning "模型自报的置信度是个好阈值"
模型自己报的置信度往往和实际准确率对不上。应该用外部信号，并用实际结果检验阈值。
:::

::: warning "暂停不过就是调用一下 `input()`"
在演示里这样没问题。到了生产环境，进程可能在等待期间挂掉。所以要用检查点保存状态，并保证恢复时重复执行也不出错。
:::

::: warning "人批准过了，操作就安全了"
审批有没有用，取决于展示了什么信息。要展示具体的操作和证据，不能只给 Agent 自己写的概括。
:::

## 讨论问题

- 列出你的 Agent 能执行的操作。哪些需要审批，哪些可以加上限制后自动执行？
- 在你的领域里，你会用什么信号来表示"置信度"？又怎样校准它？
- 为一个想要发起退款的 Agent 设计审核界面。上面必须有哪些内容？
- 人拒绝了草稿，并给了反馈。Agent 应该修改、重新规划，还是停止？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- LangGraph 文档，[Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- 动手实践：[`06-research-assistant`](/zh/projects/06-research-assistant)
