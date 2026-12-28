# 05 · LangGraph 入门

> **你将构建**：把阶段 3 的 ReAct Agent 用 LangGraph 的 `StateGraph` 重写。它包含一个 agent 节点、预置的 `ToolNode`、一条条件边、一个步数上限（`recursion_limit` 是最后一道保险）、一个可选的人工审批中断，以及一个检查点保存器（Checkpointer）。另有两张小图，分别用静态边和 `Send` 演示并行分发 / 汇总（Fan-out / Fan-in）。全部用按脚本回答的聊天模型离线测试。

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

默认演示会先用 Mermaid 格式打印编译后的图（`graph.get_graph().draw_mermaid()`），再实时输出各节点的更新：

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

没有 API key？可以[用本地模型运行（Ollama）](/zh/projects/local-models)。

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

只有传入 `require_approval` 时才会有 `review` 节点；否则 `agent` 直接进入 `tools`。

| 文件 | 职责 |
|---|---|
| `graph.py` | `AgentState`、各节点、路由函数、`build_agent()` |
| `tools.py` | `read_file`、`write_file`、`calculator`，用 LangChain `@tool` 编写，操作内存里的工作区 |
| `fake_model.py` | `ScriptedChatModel`：一个输出固定的 `BaseChatModel` |
| `fanout.py` | 用静态边实现的并行分发 / 汇总，以及用 `Send` 实现的 map-reduce |
| `main.py` | 命令行入口、按脚本运行的演示、检查点状态、并行分发演示 |

## 代码讲解

### 1. 状态与 Reducer

`MessagesState` 提供了 `messages` 键，它的 Reducer（合并函数）是 `add_messages`，所以每个节点产生的新消息都会追加进去。`steps` 没有 Reducer，每次更新都会直接替换旧值。

<<< @/../projects/05-langgraph-basics/graph.py#state

### 2. 能调用工具的假模型

LangChain 自带的假聊天模型没有实现 `bind_tools`，而 Agent 需要它。这个类继承 `BaseChatModel`，回放带 `tool_calls` 的 `AIMessage`，并记录每次收到的提示词。它每次都返回一份副本：`add_messages` 会直接在消息对象上写入 id，如果重复使用同一个对象，就会*替换*之前的消息，而不是追加一条新的。这个 bug 很容易遇到，也很难看出原因。

<<< @/../projects/05-langgraph-basics/fake_model.py#fake

### 3. 节点与工具

`agent` 节点就是一次模型调用加一次步数计数。工具就是普通的 LangChain 工具，读写的是同一个工作区字典。`ToolNode(tools, handle_tool_errors=True)` 负责执行，并把异常转换成 `ToolMessage(status="error")`，和阶段 2"错误也是结果"的原则一样。

<<< @/../projects/05-langgraph-basics/graph.py#nodes

<<< @/../projects/05-langgraph-basics/tools.py#tools

### 4. 条件边与步数上限

阶段 3 循环里"要不要继续"的判断，全在这个函数里。达到我们自己设的上限时，会返回一条消息，正常结束运行；`recursion_limit` 只是最后一道保险，触发时会抛出异常。

<<< @/../projects/05-langgraph-basics/graph.py#router

<<< @/../projects/05-langgraph-basics/graph.py#wiring

### 5. 用 `interrupt()` 实现人工审批

`review` 在有风险的调用前暂停。恢复时节点会从头重新执行，所以 `interrupt()` 之前的代码不能有任何副作用。如果人工拒绝，就给每个待执行的工具调用回一条 "Denied" 的 `ToolMessage`，再回到 `agent`，让模型知道发生了什么。这个节点返回 `Command(goto=...)`，`Command[Literal[...]]` 注解告诉 LangGraph 接下来可能去哪些节点。

<<< @/../projects/05-langgraph-basics/graph.py#review

### 6. 并行分发 / 汇总

三项检查都从 `START` 出发，在同一个超步（superstep，一批并行执行的节点）中运行，并写入 `findings`；`findings` 的 Reducer 是 `operator.add`，会把结果拼接起来。`join` 会等三项全部完成。去掉 Reducer，LangGraph 就会抛出 `InvalidUpdateError`。

<<< @/../projects/05-langgraph-basics/fanout.py#static

使用 `Send` 时，分支数量由数据决定：每篇文档一个 `count_words` 任务。

<<< @/../projects/05-langgraph-basics/fanout.py#send

## 测试覆盖了什么

| 测试 | 验证什么 |
|---|---|
| `test_full_task_with_scripted_model` | 完整流程：文件已写入、共 4 步、模型看到了工具输出 |
| `test_tool_errors_become_tool_messages` | 失败的工具变成错误 `ToolMessage`，运行继续 |
| `test_step_cap_stops_a_looping_model` | 模型一直不停时，到 `max_steps` 会强制结束，并返回一条消息 |
| `test_recursion_limit_is_a_backstop` | 上限设得很大时，`recursion_limit` 抛出 `GraphRecursionError` |
| `test_interrupt_before_risky_tool[approve/reject]` | 运行在 `review` 处暂停，恢复前不写任何文件；拒绝时发送 "Denied" |
| `test_checkpointer_keeps_thread_history` | 同一个 `thread_id` 上的两次调用共享历史 |
| `test_static_fan_out_fan_in`、`test_send_map_reduce` | 并行分支的结果由 Reducer 合并 |
| `test_safe_eval_rejects_code` | 计算器不会执行变量名或函数调用 |

## 练习

1. 用预置的 `tools_condition` 替换 `route_after_agent`，再把步数上限加回来。会少掉什么？
2. 添加一个 `compact` 节点，历史变长时用它总结旧消息（见[上下文压缩](/zh/agents/context-compaction)）。应该从哪个节点连到它？
3. 把 `InMemorySaver` 换成 `SqliteSaver`（`langgraph-checkpoint-sqlite`），在运行中途强制结束进程，然后恢复。
4. 运行后打印 `graph.get_state_history(config)`，找到 `write_file` 之前的那个检查点。
5. 用 `langchain.agents.create_agent` 重建这个 Agent，对比两张图（`draw_mermaid()`）。

下一步：[框架概览与选型](/zh/agents/framework-survey)，然后进入阶段 6 的[工作流模式](/zh/agents/workflow-patterns)。
