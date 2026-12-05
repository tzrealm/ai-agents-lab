# 人在回路

> **一句话总结**：人在回路（Human-in-the-Loop，HITL）指 Agent 在**选定的节点暂停**，让人来批准、修改、拒绝或回答问题，然后再继续。它的基本构件包括：高风险操作前的**审批关卡（Approval Gate）**、保存状态并稍后恢复的**中断（Interrupt）**、让暂停变得安全的**检查点（Checkpoint）**，以及决定何时求助的**升级（Escalation）**规则（通常由置信度或风险驱动）。好的 HITL 次数少、位置准，并且只向审核者展示做决定所需的信息。

## 背景与动机

[为什么 Agent 演示到生产就出问题](./why-demos-break)列出了各种风险：错误累积、无法撤销的操作、提示词注入。评估和沙箱能降低这些风险，但有些决定不应完全自动化——转账、给客户发邮件、删除数据、合并到生产环境、以某人的名义发布报告。

Anthropic 的 [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) 提到，Agent 可以在检查点或遇到阻碍时暂停，等待人的反馈；而设置停止条件（如最大迭代次数）有助于保持控制。问题不在于*要不要*让人参与，而在于**在哪里**、**多频繁**，以及**提供什么信息**。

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
| **审批关卡** | 执行在某个操作前停下，直到有人说"是"或"否" | Shell 命令、支付、发邮件、发布 |
| **编辑 / 审阅** | 人修改提议的操作或内容，然后继续 | 工具参数、草稿、计划 |
| **澄清问题** | Agent 询问缺失的信息 | 含糊的请求 |
| **升级** | Agent 在力不从心时把案例交给人 | 置信度低、政策边界情况、反复失败 |
| **用户中断** | 人在任务中途叫停或改变 Agent 的方向 | Agent 跑偏了（参见[会话与中断](./sessions-interrupts)） |

### 中断与检查点

一次暂停可能持续几秒，也可能持续几天，期间 Agent 的进程可能已经重启。所以"等人回复"实际上意味着：

1. 把状态（消息、计划、待执行操作）**存为检查点**，写入持久化存储。
2. 向人**发出请求**——在 UI 里、聊天消息里或工单里。
3. 拿到人的答复后，从检查点**恢复**。

[LangGraph](./langgraph) 是这种设计的一个好例子。它的[中断（interrupts）](https://docs.langchain.com/oss/python/langgraph/interrupts)是这样工作的：

- 在节点中调用 `interrupt(value)` 会暂停图的执行，并通过**检查点器（checkpointer）**保存状态；这个值会在 `__interrupt__` 下返回给调用者。
- 配置中的 **thread id** 用来标识要恢复哪份保存的状态。
- 用同一个 thread id 和 `Command(resume=...)` 再次调用图即可恢复；这个值会成为 `interrupt()` 的返回值。
- 恢复时，节点会**从头重新执行**，所以 `interrupt()` 之前的代码会再跑一遍。中断之前的副作用必须是幂等的——或者把它们放到中断之后。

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

文档还提醒：不要用裸的 `try/except` 包住 `interrupt()`（它是通过抛出异常来工作的），也不要在不同运行之间调整 interrupt 调用的顺序，因为恢复值是按位置匹配的。

### 何时询问：风险与置信度

每一步都询问，会让人养成不看内容就点"批准"的习惯。应当**按操作**依据风险决定，**按案例**依据置信度决定：

| | 低风险（读取、搜索、起草） | 高风险（写入、发送、支付、删除） |
|---|---|---|
| **高置信度** | 直接执行 | 询问，或在严格限制内执行（金额上限、白名单） |
| **低置信度** | 执行，并在最终审核中标记 | 一律询问，或升级 |

"置信度"必须来自你信得过的信号，而不是模型自己说"我有 95% 的把握"。更好的信号包括：评估器依据明确标准给出的结论、测试是否通过、多次采样是否一致、检索分数、基于以往升级案例训练的分类器，或者简单规则（新的收件人、金额超过阈值、第一次改动这个文件）。要用真实结果来校准阈值——参见[评估 Agent](./evaluating-agents)。

**升级**是案例层面的做法：尝试 N 次仍失败、遇到政策边界情况，或用户要求人工处理时，把案例连同已尝试内容的摘要一起交出去，让接手的人不必从零开始。

### 审核 Agent 操作的交互体验

一个审核请求的好坏，取决于它展示了什么：

- **确切的操作**，而不是转述：命令、diff、邮件正文、金额和收款人。
- **原因**：Agent 的简短理由和证据（来源、测试结果）。
- **不确定之处**：未解决的问题、评估器的异议、Agent 无法核实的内容。
- **影响范围**：能否撤销、会影响到谁。
- **清晰的选项**：批准、修改、附带反馈地拒绝——以及每个选项之后会发生什么。
- **批量处理**：把同类的低风险审批合并处理；高风险的绝不合并。
- **审计日志**：谁在什么时候批准了什么。

Claude Code 和 Codex CLI 在工具调用的审批模式上提供了现成的范例，参见[权限与沙箱](./permissions-sandboxing)。

## 代码示例

本阶段的项目在"发布"报告之前设置了一个审批关卡。钩子会收到草稿、来源、评估器跑了几轮、评估器是否满意，以及所有未解决的问题：

<<< @/../projects/06-research-assistant/approval.py#console

测试中改为传入 `auto_approve` 或 `auto_deny`，因此整条流水线可以离线运行；被拒绝的报告会保留草稿，但永远不会设置 `final`。由于评估器可能在达到轮数上限时仍未批准就停止，系统会明确告诉审核者何时需要看得更仔细。

## 常见误区

::: warning "审批越多越安全"
审批疲劳是真实存在的。提示太多，人就会一律批准。只为少数真正重要的操作设关卡，其余的在限制范围内自动化。
:::

::: warning "模型自报的置信度是个好阈值"
自报的置信度往往校准得很差。应使用外部信号，并用实际结果检验阈值。
:::

::: warning "暂停不过就是调用一下 `input()`"
在演示里这样没问题。到了生产环境，进程可能在等待期间挂掉。你需要带检查点的状态和幂等的恢复。
:::

::: warning "人批准过了，操作就安全了"
审批的质量取决于展示的信息。要展示确切的操作和证据，而不是 Agent 对它的概括。
:::

## 讨论问题

- 列出你的 Agent 能执行的操作。哪些需要审批关卡，哪些可以在限制内自动化？
- 在你的领域里，你会用什么信号来表示"置信度"？又如何校准它？
- 为一个想要发起退款的 Agent 设计审核界面。上面必须有哪些内容？
- 人带着反馈拒绝了草稿。Agent 应该修改、重新规划，还是停止？

## 参考资料

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- LangGraph 文档，[Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- 动手实践：[`06-research-assistant`](/zh/projects/06-research-assistant)
