# 深入 LangGraph

> **一句话总结**：LangGraph 把 Agent 或工作流表示成**一张共享状态的图**。**状态**（State）是一个带类型的字典；**节点**（Node）是函数，返回对状态的部分更新；**边**（Edge，分固定边和条件边）决定接下来运行哪个节点。**Reducer**（合并函数）规定更新怎样合并，有了它，并行分支才能安全运行。编译图时加上**检查点保存器**（Checkpointer），就能保存状态、恢复线程，还能用**中断**（Interrupt）实现人工介入。阶段 3 里手写的 Agent 循环，在这里变成两个节点加一条条件边。

## 背景与动机

[手写的 Agent 循环](./agent-loop-react)简短透明，很多 Agent 用它就够了。但随着需求增长，循环里会多出许多和模型无关的事情：

- **分支**：转到审核节点、备用方案或人工处理。
- **并行**：同时运行三项检查，再合并结果。
- **持久化**：一次 40 步的运行中途崩溃了，也能接着跑。
- **暂停**：在危险操作前停下，等几个小时的审批，再从原处继续。
- **查看状态**：查看并回放每一步的状态。

这些用纯 Python 都能实现，但很多团队最后都在重复造轮子。[LangGraph](https://github.com/langchain-ai/langgraph) 是一个提供这些能力的底层编排库。它的图模型借鉴了 Pregel 的"超步（superstep）"思路：可以运行的节点在同一步里一起运行，等更新都写入状态，再开始下一步。

LangGraph 属于 LangChain 生态，但不要求使用 LangChain 的高层抽象，节点里可以调用任何模型或 SDK。

## 核心概念

### 状态、节点、边

| 概念 | 是什么 | 代码 |
|---|---|---|
| **状态** | 所有节点共享读取的数据，通常是 `TypedDict`（也可以是 Pydantic 模型或 dataclass） | `class AgentState(MessagesState): steps: int` |
| **节点** | 函数 `state -> 部分更新`（只含部分键的字典） | `builder.add_node("agent", agent)` |
| **边** | 从一个节点固定走到下一个节点 | `builder.add_edge("tools", "agent")` |
| **条件边** | 根据状态返回下一个（或多个）节点名的函数 | `builder.add_conditional_edges("agent", route)` |
| `START` / `END` | 虚拟的入口和出口节点 | `builder.add_edge(START, "agent")` |
| **编译** | 校验图结构，返回可以 `invoke` / `stream` 的对象 | `graph = builder.compile(checkpointer=...)` |

```mermaid
flowchart LR
    S([START]) --> A[agent]
    A -->|有工具调用| T[tools]
    T --> A
    A -->|达到步数上限| G[give_up]
    A -->|最终回答| E([END])
    G --> E
```

这就是项目 [`05-langgraph-basics`](/zh/projects/05-langgraph-basics) 里的图。和阶段 3 的循环对照一下：

| 手写循环 | LangGraph |
|---|---|
| 不断追加的 `messages` 列表 | 带 `add_messages` Reducer 的 `messages` 键 |
| `reply = llm(messages, tools)` | `agent` 节点 |
| `for call in reply.tool_calls: run(call)` | `tools` 节点（预置的 `ToolNode`） |
| `if not reply.tool_calls: return` | 指向 `END` 的条件边 |
| `for _ in range(max_steps)` | 状态里的 `steps` 计数器 + 转到 `give_up` 的路由，再用 `recursion_limit` 做最后一道限制 |
| 临时加的日志 | `graph.stream(...)`、检查点、`get_state_history` |

### Reducer

没有 Reducer 时，节点的更新会**覆盖**对应的键；有 Reducer 时，由它把旧值和更新合并：

```python
from typing import Annotated, TypedDict
import operator
from langgraph.graph.message import add_messages

class State(TypedDict):
    messages: Annotated[list, add_messages]     # append, and replace by message id
    findings: Annotated[list[str], operator.add] # concatenate lists
    report: str                                  # last write wins
```

`MessagesState`（来自 `langgraph.graph`）是现成的状态类型，自带一个使用 `add_messages` 的 `messages` 键。继承它就能添加自己的字段。

并行时 Reducer 最重要。如果同一超步里有两个节点写同一个键，而这个键没有 Reducer，LangGraph 会抛出 `InvalidUpdateError`，因为它不知道该以哪个值为准。

### 并行分发与汇总

**静态的并行分发**（fan-out）：一个节点引出多条边，目标节点在同一超步中运行。起点写成列表的边负责汇总（fan-in）：

```python
for name in ["length", "numbers", "hedging"]:
    builder.add_edge(START, name)                      # fan-out
builder.add_edge(["length", "numbers", "hedging"], "join")  # fan-in: waits for all
```

**用 `Send` 动态并行分发**：如果分支数量要到运行时才知道（每篇文档一个、每个子主题一个），就让条件边返回一组 `Send(node, input)` 对象。每个 `Send` 都用自己的输入运行目标节点，再由 Reducer 收集结果。这就是 LangGraph 的 map-reduce 模式，也是[工作流模式](./workflow-patterns)中编排者-执行者（Orchestrator-Workers）模式的基础。

```python
from langgraph.types import Send

def fan_out(state):
    return [Send("count_words", {"document": d}) for d in state["documents"]]

builder.add_conditional_edges(START, fan_out, ["count_words"])
```

### Command：一步完成更新和路由

节点可以不返回字典，而是返回 `Command(update={...}, goto="next_node")`，既修改状态，又指定下一个节点，不再需要单独的条件边。给返回类型加上注解（`-> Command[Literal["a", "b"]]`），LangGraph 才能把图画出来。不要再给同一个节点加静态边，因为静态边仍然会触发。

### 预置组件

- `ToolNode`（来自 `langgraph.prebuilt`）执行最后一条 AI 消息中的所有工具调用，并返回 `ToolMessage`。传入 `handle_tool_errors=True`，异常会变成模型能读懂的错误消息，不会让整个运行崩溃。
- `tools_condition` 是现成的路由函数：有工具调用就去 `"tools"`，否则去 `END`。
- 完整的预置 ReAct Agent 以前是 `langgraph.prebuilt.create_react_agent`。LangGraph v1 已弃用它，改用 `langchain.agents` 中的 `create_agent`，它会替你构建一张 LangGraph 图。需要自定义节点、路由或状态时，自己写图；标准循环够用时，用预置 Agent。

### 检查点与持久化

编译时传入检查点保存器，LangGraph 会在每个超步之后保存一份状态**检查点（checkpoint）**，按你在 config 中指定的**线程**（thread）分组：

```python
from langgraph.checkpoint.memory import InMemorySaver

graph = builder.compile(checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "user-42"}}
graph.invoke({"messages": [("user", "hi")]}, config)
graph.invoke({"messages": [("user", "and again")]}, config)   # continues the thread
graph.get_state(config)            # latest snapshot: values, next nodes
graph.get_state_history(config)    # every checkpoint, for debugging or time travel
```

| 检查点保存器 | 所在包 | 适用场景 |
|---|---|---|
| `InMemorySaver` | `langgraph` | 测试和演示（重启即丢失） |
| `SqliteSaver` | `langgraph-checkpoint-sqlite` | 本地开发 |
| `PostgresSaver` | `langgraph-checkpoint-postgres` | 生产环境 |

#### 检查点里有什么

| 数据 | 用途 |
|---|---|
| 状态的值 | 你定义的键，例如 `messages` 和 `steps` |
| 调度信息 | 各通道（channel）的版本号，以及每个节点看过哪些版本。LangGraph 据此算出接下来运行哪些节点 |
| 标识和元数据 | 线程 id、检查点 id、父检查点、时间、来源和超步序号，用来把检查点串成历史 |
| 待处理的写入（pending writes） | 和检查点存在一起：中断时传出的内容、恢复时传入的值，以及超步完成之前已经跑完的节点的输出 |

**状态以外的东西都不会保存**，例如节点里的局部变量、被工具修改的对象和磁盘上的文件。重启之后，消息里可能写着工具已经写入了某些内容，实际上却已经不在了。这类数据要放进状态，或者存到持久化存储里。

检查点是**短期记忆，每个线程各存各的**。如果要跨线程共享记忆（用户偏好、学到的事实），LangGraph 另有**存储**（store）机制（如 `InMemoryStore`，通过 `compile(store=...)` 传入），见 [Agentic RAG 与记忆](./agentic-rag-memory)。

### 中断：人工介入

在节点中调用 `interrupt(value)` 会暂停运行，并把 `value` 交给调用方。在同一个线程上用 `Command(resume=...)` 再次调用图，运行就会恢复，传入的值就是 `interrupt()` 的返回值：

```python
from langgraph.types import interrupt, Command

def review(state):
    decision = interrupt({"question": "Approve?", "tool_calls": state["messages"][-1].tool_calls})
    return Command(goto="tools" if decision == "approve" else "agent")

paused = graph.invoke(inputs, config)          # paused["__interrupt__"] holds the payload
final = graph.invoke(Command(resume="approve"), config)
```

文档里有两条规则：中断**需要检查点保存器和线程 id**；恢复时节点会**从头开始重新执行**。所以 `interrupt()` 之前的代码会运行两次，必须保证重复执行也没问题。[人工介入](./human-in-the-loop)一文会讨论什么时候该问、该展示什么。

### 限制

`recursion_limit` 限制单次运行的超步数，超出时抛出 `GraphRecursionError`。新版本的默认值很大（LangGraph 1.2 中为 10,007），所以它只是最后一道保险，不能当预算用。可以每次运行单独设置（在 config 顶层写 `{"recursion_limit": 50}`），再像项目里那样，在状态中自己控制步数、时间和成本预算。使用检查点保存器时，这些计数会带到同一线程的下一轮，所以按轮计算的预算要在收到新的用户消息时重置。

## 代码示例

[`05-langgraph-basics`](/zh/projects/05-langgraph-basics) 的核心是路由函数，以及怎样把图连起来：

```python
def route_after_agent(state: AgentState) -> str:
    last = state["messages"][-1]
    if not last.tool_calls:
        return END
    if state["steps"] >= max_steps:
        return "give_up"
    return "tools"

builder = StateGraph(AgentState)
builder.add_node("agent", agent)              # calls the model, increments steps
builder.add_node("tools", ToolNode(tools, handle_tool_errors=True))
builder.add_node("give_up", give_up)
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route_after_agent, ["tools", "give_up", END])
builder.add_edge("tools", "agent")
builder.add_edge("give_up", END)
graph = builder.compile(checkpointer=InMemorySaver())
```

项目的测试用一个按脚本回答的聊天模型来驱动这张图，它返回带 `tool_calls` 的 `AIMessage`。测试覆盖步数上限、递归上限、工具错误、线程历史、批准/拒绝中断，以及两种并行分发方式，全部离线运行。

## 常见误区

::: warning "用了 LangGraph，Agent 就更聪明了"
它改变的是控制流的写法，并增加了持久化和暂停能力。做决定的仍然是模型，决定得好不好仍然取决于上下文和工具。差的提示词放进图里，还是差的提示词。
:::

::: warning "每个 Agent 都应该写成图"
只有一个循环、几个工具时，30 行的手写版本更容易阅读和调试。等真正需要分支、并行、持久化或中断时再用图，不要提前用。见[框架概览](./framework-survey)。
:::

::: warning "recursion_limit 就是我的步数预算"
它计算的是超步数（顺序执行的每个节点都算一步，所以一轮 agent→tools 算两步），而且默认值非常大。请在状态里单独记录预算，用完时返回一条消息，正常结束运行。
:::

::: warning "interrupt() 之前的代码只会运行一次"
恢复时整个节点会从头再跑一遍。如果在 `interrupt()` 之前发邮件或写文件，这件事就会做两次。把副作用放在中断之后，或者放到单独的节点里。
:::

## 讨论问题

- 你在阶段 3 写的 Agent 改写成图之后，哪些部分变简单了？哪些变得更难看懂？
- 上下文压缩应该放在这张图的哪里：`agent` 节点里、单独的节点，还是 Reducer？
- 设计一张图："并行研究三个子主题，然后写一份报告"。哪些键需要 Reducer？
- 什么时候选 `create_agent` 而不是手写 `StateGraph`？什么时候反过来？

## 参考资料

- LangGraph 文档：[Overview](https://docs.langchain.com/oss/python/langgraph/overview)、[Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)、[Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)、[Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangGraph v1 迁移指南](https://docs.langchain.com/oss/python/migrate/langgraph-v1)（`create_react_agent` → `langchain.agents.create_agent`）
- GitHub 上的 [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph)
- Malewicz 等，[Pregel: a system for large-scale graph processing](https://research.google/pubs/pregel-a-system-for-large-scale-graph-processing/)，SIGMOD 2010（LangGraph 引用的超步模型）
- Anthropic，[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)（文中的工作流模式都可以用图来实现）
