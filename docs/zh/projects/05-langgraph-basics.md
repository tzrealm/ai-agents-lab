# 05 · LangGraph 入门

> **你将构建**：把阶段 3 的 ReAct Agent 用 LangGraph 的 `StateGraph` 重写。它包含一个 agent 节点、预置的 `ToolNode`、一条条件边、一个步数上限（`recursion_limit` 是最后一道保险）、一个可选的人工审批中断，以及一个检查点保存器（Checkpointer）。另有两张小图，分别用静态边和 `Send` 演示并行分发 / 汇总（Fan-out / Fan-in）。全部用按脚本回答的聊天模型离线测试。

- **先读**：[深入 LangGraph](/zh/agents/langgraph)、[Agent 循环与 ReAct](/zh/agents/agent-loop-react)（手写版本）
- **源码**：仓库中的 `projects/05-langgraph-basics/`
- **阶段**：[阶段 5 · 工具生态与框架](/zh/roadmap)

## 学习要点

这个 Agent 做的事和阶段 3 一样，变的是表达方式：

| 手写循环 | 在这张图里 | 小节 |
|---|---|---|
| 不断追加的 `messages` 列表 | 带 `add_messages` Reducer 的状态键 | [1](#_1-状态与-reducer) |
| 调用模型、执行工具 | `agent` 节点和预置的 `ToolNode` | [2](#_2-节点与工具) |
| "要不要继续"的判断和步数限制 | 条件边、步数上限和 `recursion_limit` | [3](#_3-条件边与两道停止保险) |
| 没有对应：暂停等人确认 | `interrupt()` 加检查点保存器 | [4](#_4-用-interrupt-实现人工审批) |
| 没有对应：并行分支 | 静态边或 `Send`，由 Reducer 合并 | [5](#_5-并行分发-汇总) |

## 运行

```bash
cd projects/05-langgraph-basics
uv sync
uv run python main.py     # scripted model, offline, deterministic
uv run pytest             # no network, no key
```

演示会先用 Mermaid 格式打印编译后的图（`graph.get_graph().draw_mermaid()`），再实时输出各节点的更新：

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

磁盘上并没有 `trip.txt` 和 `summary.txt`，它们只是一个 Python 字典里的键：`main.py` 把 `WORKSPACE` 复制成 `files`，工具读写的就是这个字典。程序退出后，内容就没了。

演示最后会运行两张并行分发的小图。想用真实模型代替脚本：

```bash
export ANTHROPIC_API_KEY=...          # never commit keys
uv sync --extra anthropic
uv run python main.py --provider anthropic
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
| `main.py` | 命令行入口（`--max-steps`、`--approve`）、按脚本运行的演示、检查点状态、并行分发演示 |

## 代码讲解

### 1. 状态与 Reducer

节点只返回想更新的键，**Reducer**（合并函数）决定每个更新怎样并入状态。`MessagesState` 提供了 `messages` 键，它的 Reducer 是 `add_messages`，所以新消息会追加进去。`steps` 没有 Reducer，每次更新都会直接替换旧值。

<<< @/../projects/05-langgraph-basics/graph.py#state

`messages` 里的每一项都是 LangChain 的消息对象，类型表示这条消息由谁产生：

| 类型 | 由谁产生 | 在本项目中 |
|---|---|---|
| `SystemMessage` | 开发者 | `SYSTEM_PROMPT`，每次调用模型时临时加上，不存入状态 |
| `HumanMessage` | 用户 | `TASK` |
| `AIMessage` | 模型 | 最终回答，或带 `tool_calls` 的工具调用请求 |
| `ToolMessage` | 工具 | 一次工具调用的结果 |

`main.py` 传入的是 `("user", TASK)`，`add_messages` 会把这个元组转换成 `HumanMessage`。

### 2. 节点与工具

`graph.stream()` 是执行引擎，负责决定接下来运行哪个节点、把更新合并到状态里，并保存检查点。具体的工作在节点里完成：`agent` 调用模型，`ToolNode` 调用 `tools.py` 里的函数。设置 `stream_mode="updates"` 后，引擎每次给出的是节点返回的更新（以节点名为键），而不是完整状态。`main.py` 打印的就是这些更新。

`agent` 节点就是一次模型调用加一次步数计数。检查点保存器会把 `steps` 和其他状态一起保存，所以节点看到新的用户消息时，会重新开始计数。否则对话一长，多轮加起来就会用完步数上限。

<<< @/../projects/05-langgraph-basics/graph.py#nodes

工具就是普通的 LangChain 工具，读写的是同一个工作区字典。`ToolNode(tools, handle_tool_errors=True)` 负责执行，并把异常转换成 `ToolMessage(status="error")`，和阶段 2"错误也是结果"的原则一样。

<<< @/../projects/05-langgraph-basics/tools.py#tools

### 3. 条件边与两道停止保险

阶段 3 循环里"要不要继续"的判断，全在这个函数里：

<<< @/../projects/05-langgraph-basics/graph.py#router

运行有两道限制：

- **`max_steps`** 是我们自己设的上限，限制每轮对话调用模型的次数。达到上限就转到 `give_up`，返回一条消息，正常结束。这时模型最后一条回复里还有等待执行的工具调用，所以 `give_up` 会给每个调用回一条 "Not run"。模型 API 通常要求每个工具调用都有结果，缺了的话，同一线程的下一轮对话可能会报错。
- **`recursion_limit`** 是 LangGraph 的最后一道保险，触发时会抛出 `GraphRecursionError`。

<<< @/../projects/05-langgraph-basics/graph.py#wiring

### 4. 用 `interrupt()` 实现人工审批

`review` 在有风险的调用前暂停，检查点保存器负责保存状态，直到有人用 `Command(resume=...)` 恢复。恢复时节点会**从头**重新执行，所以 `interrupt()` 之前的代码不能有任何副作用。

如果人工拒绝，就给每个待执行的工具调用回一条 "Denied" 的 `ToolMessage`，再回到 `agent`，让模型知道发生了什么。这个节点返回 `Command(goto=...)`，`Command[Literal[...]]` 注解告诉 LangGraph 接下来可能去哪些节点。

<<< @/../projects/05-langgraph-basics/graph.py#review

### 5. 并行分发 / 汇总

**静态边**：分支数量在代码里就定好了。三项检查都从 `START` 出发，在同一个超步（superstep，一批并行执行的节点）中运行，并写入 `findings`；`findings` 的 Reducer 是 `operator.add`，会把结果拼接起来。`join` 会等三项全部完成。

<<< @/../projects/05-langgraph-basics/fanout.py#static

**`Send`**：分支数量由数据决定，每篇文档一个 `count_words` 任务。

<<< @/../projects/05-langgraph-basics/fanout.py#send

## 怎么测试

分三层来做：先跑自动化测试，再亲手运行观察，最后故意改坏代码，看哪个测试会发现。

### 自动化测试

`uv run pytest` 不需要真实模型，由按脚本回答的假模型代替。LangChain 自带的假聊天模型没有实现 `bind_tools`，而 Agent 需要它，所以这里继承 `BaseChatModel` 写了一个：它回放带 `tool_calls` 的 `AIMessage`，并记录每次收到的提示词。

<<< @/../projects/05-langgraph-basics/fake_model.py#fake

| 主题 | 测试 | 验证什么 |
|---|---|---|
| 完整流程 | `test_full_task_with_scripted_model` | 文件已写入、共 4 步、模型看到了工具输出 |
| 工具 | `test_tool_errors_become_tool_messages` | 失败的工具变成错误 `ToolMessage`，运行继续 |
| | `test_safe_eval_rejects_code` | 计算器不会执行变量名或函数调用 |
| 停止条件 | `test_step_cap_stops_a_looping_model` | 模型一直不停时，到 `max_steps` 会强制结束，并返回一条消息 |
| | `test_step_cap_restarts_on_each_turn` | 同一线程的多轮对话不共用步数额度 |
| | `test_give_up_answers_pending_tool_calls` | 被跳过的工具调用都有结果，而且一个都没有执行 |
| | `test_recursion_limit_is_a_backstop` | 上限设得很大时，`recursion_limit` 抛出 `GraphRecursionError` |
| 暂停与记忆 | `test_interrupt_before_risky_tool[approve/reject]` | 恢复前不写任何文件；拒绝时发送 "Denied" |
| | `test_checkpointer_keeps_thread_history` | 同一个 `thread_id` 上的两次调用共享历史 |
| 并行 | `test_static_fan_out_fan_in`、`test_send_map_reduce` | 并行分支的结果由 Reducer 合并 |

用 `-k` 可以只跑某个主题，例如 `uv run pytest -v -k interrupt`。

### 手动测试

| # | 运行 | 应该看到 | 为什么测 |
|---|---|---|---|
| 1 | `uv run python main.py` | `agent` 和 `tools` 交替出现，最后是 `Steps: 4, messages: 8` | 看清循环在图里怎么走 |
| 2 | `uv run python main.py --max-steps 2` | 先是 `Not run: step limit reached.`，然后是 `Stopped: reached the 2-step limit.` | 达到上限时正常结束，不抛异常 |
| 3 | `uv run python main.py --approve`，输入 `y` | 在 `write_file` 之前暂停，批准后写入文件 | 运行能从暂停的地方继续 |
| 4 | 同样的命令，输入 `n` | `Denied by the user.` 和 `summary.txt: None` | 被拒绝的工具确实没有执行 |

第 4 步里，假模型**仍然会说**摘要在 `summary.txt` 里，因为它只会回放固定的回答，不会对拒绝作出反应。所以要看文件的实际状态，不要只看模型怎么说。想观察模型被拒绝后会怎么做，可以加上 `--provider anthropic`。

### 故意改坏

每次只改一处，运行 `uv run pytest`，看完再改回来：

| 改动 | 哪里会失败 | 说明什么 |
|---|---|---|
| `fanout.py`：把 `findings` 的类型改成普通的 `list[str]` | `test_static_fan_out_fan_in` 抛出 `InvalidUpdateError` | 并行写同一个键时必须有 Reducer |
| `graph.py`：改成 `handle_tool_errors=False` | `test_tool_errors_become_tool_messages` 抛出 `ValueError` | 不处理的话，一次工具出错就会中断整个运行 |
| `graph.py`：把 `steps = 0 if new_turn else ...` 这一行改成 `steps = state.get("steps", 0)` | `test_step_cap_restarts_on_each_turn` | 检查点里的状态会带到下一轮 |
| `fake_model.py`：去掉 `.model_copy(deep=True)` | `test_step_cap_stops_a_looping_model` 和 `test_recursion_limit_is_a_backstop` | id 相同时，`add_messages` 会替换旧消息 |

这些测试检查的是**图本身**：路由、限制、暂停和合并。它们不能说明真实模型会不会选对工具、答得好不好，那是[评估](/zh/agents/evaluating-agents)要做的事。

## 常见的坑

- **给 `operator.add` 的键返回整个列表**：只返回新增的部分，否则旧内容会重复。
- **忘了检查点保存器会保存所有键**：按轮计算的计数器，每轮都要重置。
- **留下没有结果的工具调用**：不管是提前停止还是被人拒绝，每个工具调用都要有结果。
- **在 `interrupt()` 之前产生副作用**：恢复时会再执行一次。
- **重复使用同一个消息对象**：`add_messages` 会直接在对象上写入 id，再次使用时会替换之前的消息，而不是追加一条新的。

## 练习

1. 用预置的 `tools_condition` 替换 `route_after_agent`，再把步数上限加回来。会少掉什么？
2. 添加一个 `compact` 节点，历史变长时用它总结旧消息（见[上下文压缩](/zh/agents/context-compaction)）。应该从哪个节点连到它？
3. 把 `InMemorySaver` 换成 `SqliteSaver`（`langgraph-checkpoint-sqlite`），在 `write_file` 刚执行完时强制结束进程，然后传入 `None` 作为输入来恢复运行。消息里说文件已经写入，但它还在 `files` 里吗？想办法解决这个问题（提示：[检查点里有什么](/zh/agents/langgraph#检查点里有什么)）。
4. 运行后打印 `graph.get_state_history(config)`，找到 `write_file` 之前的那个检查点。
5. 用 `langchain.agents.create_agent` 重建这个 Agent，对比两张图（`draw_mermaid()`）。

下一步：[框架概览与选型](/zh/agents/framework-survey)，然后进入阶段 6 的[工作流模式](/zh/agents/workflow-patterns)。
