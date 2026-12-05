# 05 · LangGraph 入门

> **你将构建**：把阶段 3 的 ReAct Agent 用 LangGraph 的 `StateGraph` 重写。它包含一个 agent 节点、预置的 `ToolNode`、一条条件边、一个步数上限（以 `recursion_limit` 兜底）、一个可选的人工审批中断，以及一个检查点保存器。另有两张小图，分别演示用静态边和用 `Send` 实现扇出 / 扇入。全部用脚本化的聊天模型离线测试。

- **先读**：[深入 LangGraph](/zh/agents/langgraph)、[Agent 循环与 ReAct](/zh/agents/agent-loop-react)（手写版本）
- **源码**：仓库中的 `projects/05-langgraph-basics/`
- **阶段**：[阶段 5 · 工具生态与框架](/zh/roadmap)

## 运行

```bash
cd projects/05-langgraph-basics
uv sync
uv run python main.py     # scripted model, offline, deterministic
uv run pytest             # no network, no key

# optional: real model via langchain-anthropic
export ANTHROPIC_API_KEY=...          # never commit keys
uv sync --extra anthropic
uv run python main.py --provider anthropic
```

默认演示会先把编译后的图打印成 Mermaid（`graph.get_graph().draw_mermaid()`），再流式输出各节点的更新：

```text
[agent] read_file({'path': 'trip.txt'})
[tools] Flights: 420 | Hotel: 3 nights at 95 per night | Food: 150
[agent] calculator({'expression': '420 + 3 * 95 + 150'})
[tools] 855
[agent] write_file({'path': 'summary.txt', 'content': 'Trip total: 855 (flights 420, hotel 285, food 150).'})
[tools] Wrote 51 characters to summary.txt.
[agent] The trip costs 855 in total; the summary is in summary.txt.

Steps: 4, messages: 8
```

## 架构

```mermaid
flowchart LR
    S([START]) --> A[agent]
    A -->|有工具调用| R{"review？"}
    R -->|已批准或<br/>无风险| T[tools]
    R -->|被拒绝| A
    T --> A
    A -->|"步数 ≥ 上限"| G[give_up]
    A -->|回答| E([END])
    G --> E
```

只有传入 `require_approval` 时才会有 `review` 节点；否则 `agent` 直接路由到 `tools`。

| 文件 | 职责 |
|---|---|
| `graph.py` | `AgentState`、各节点、路由函数、`build_agent()` |
| `tools.py` | 基于内存工作区的 `read_file`、`write_file`、`calculator`，写成 LangChain `@tool` |
| `fake_model.py` | `ScriptedChatModel`：一个确定性的 `BaseChatModel` |
| `fanout.py` | 静态扇出 / 扇入，以及 `Send` 版 map-reduce |
| `main.py` | 命令行入口、脚本化运行、检查点状态、扇出演示 |

## 代码讲解

### 1. 状态与归约器

`MessagesState` 提供一个带 `add_messages` 归约器的 `messages` 键，每个节点产生的新消息都会被追加。`steps` 没有归约器，每次更新都会直接替换。

<<< @/../projects/05-langgraph-basics/graph.py#state

### 2. 能调用工具的假模型

LangChain 自带的假聊天模型没有实现 `bind_tools`，而 Agent 需要它。这个类继承 `BaseChatModel`，回放带 `tool_calls` 的 `AIMessage`，并记录每次收到的提示。它每次都返回一份副本：`add_messages` 会就地给消息分配 id，如果重复使用同一个对象，就会*替换*之前的轮次，而不是追加新的一轮。这个 bug 很容易踩到，调试起来也很费解。

<<< @/../projects/05-langgraph-basics/fake_model.py#fake

### 3. 节点与工具

`agent` 节点就是一次模型调用加一次步数计数。工具是绑定到一个工作区字典上的普通 LangChain 工具。`ToolNode(tools, handle_tool_errors=True)` 负责执行，并把异常转换成 `ToolMessage(status="error")`，与阶段 2"错误也是结果"的原则一致。

<<< @/../projects/05-langgraph-basics/graph.py#nodes

<<< @/../projects/05-langgraph-basics/tools.py#tools

### 4. 条件边与步数上限

这个函数就是阶段 3 循环中"是否继续"的全部逻辑。我们自己的上限会用一条消息干净地结束运行；`recursion_limit` 只是兜底，触发时会抛出异常。

<<< @/../projects/05-langgraph-basics/graph.py#router

<<< @/../projects/05-langgraph-basics/graph.py#wiring

### 5. 用 `interrupt()` 实现人工审批

`review` 在有风险的调用前暂停。恢复时节点会从头重新执行，所以 `interrupt()` 之前不能有任何副作用。如果被拒绝，就给每个待执行的工具调用回一条 "Denied" 的 `ToolMessage`，再回到 `agent`，让模型知道发生了什么。该节点返回 `Command(goto=...)`，`Command[Literal[...]]` 注解告诉 LangGraph 可能去往哪些节点。

<<< @/../projects/05-langgraph-basics/graph.py#review

### 6. 扇出 / 扇入

三项检查都从 `START` 出发，在同一个超步中运行，并写入 `findings`；`findings` 的 `operator.add` 归约器把结果拼接起来。`join` 会等三者全部完成。去掉归约器，LangGraph 就会抛出 `InvalidUpdateError`。

<<< @/../projects/05-langgraph-basics/fanout.py#static

使用 `Send` 时，分支数量由数据决定：每篇文档一个 `count_words` 任务。

<<< @/../projects/05-langgraph-basics/fanout.py#send

## 测试覆盖了什么

| 测试 | 验证的性质 |
|---|---|
| `test_full_task_with_scripted_model` | 端到端：文件已写入、共 4 步、模型看到了工具输出 |
| `test_tool_errors_become_tool_messages` | 失败的工具变成错误 `ToolMessage`，运行继续 |
| `test_step_cap_stops_a_looping_model` | 永不停止的模型在 `max_steps` 处被截断，并附一条消息 |
| `test_recursion_limit_is_a_backstop` | 上限设得很大时，`recursion_limit` 抛出 `GraphRecursionError` |
| `test_interrupt_before_risky_tool[approve/reject]` | 运行在 `review` 处暂停，恢复前不写任何文件；拒绝时发送 "Denied" |
| `test_checkpointer_keeps_thread_history` | 同一个 `thread_id` 上的两次调用共享历史 |
| `test_static_fan_out_fan_in`、`test_send_map_reduce` | 并行分支通过归约器合并 |
| `test_safe_eval_rejects_code` | 计算器绝不执行名称或函数调用 |

## 练习

1. 用预置的 `tools_condition` 替换 `route_after_agent`，再把步数上限加回来。你失去了什么？
2. 添加一个 `compact` 节点，在历史变长时总结旧消息（见[上下文压缩](/zh/agents/context-compaction)）。指向它的边应该从哪里出发？
3. 把 `InMemorySaver` 换成 `SqliteSaver`（`langgraph-checkpoint-sqlite`），在运行中途杀掉进程，然后恢复。
4. 运行后打印 `graph.get_state_history(config)`，找到 `write_file` 之前的那个检查点。
5. 用 `langchain.agents.create_agent` 重建这个 Agent，对比两张图（`draw_mermaid()`）。

下一步：[框架概览与选型](/zh/agents/framework-survey)，然后进入阶段 6 的[工作流模式](/zh/agents/workflow-patterns)。
