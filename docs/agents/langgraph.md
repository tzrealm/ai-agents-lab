# LangGraph in Depth

> **TL;DR**: LangGraph models an agent or workflow as a **graph over shared state**. **State** is a typed dict, **nodes** are functions that return partial state updates, and **edges** (fixed or conditional) decide which node runs next. **Reducers** define how updates merge, which is what makes parallel branches safe. Compile the graph with a **checkpointer** and you get persistence, resumable threads, and human-in-the-loop **interrupts**. The agent loop you wrote by hand in stage 3 becomes two nodes and one conditional edge.

## Background and motivation

The [hand-written agent loop](./agent-loop-react) is short and transparent, and for many agents it's all you need. As requirements grow, the loop picks up concerns that have nothing to do with the model:

- **Branching**: route to a reviewer node, a fallback, or a human.
- **Parallelism**: run three checks at once and merge the results.
- **Durability**: survive a crash halfway through a 40-step run.
- **Pausing**: stop before a risky action, wait hours for approval, then resume exactly where you were.
- **Inspection**: see and replay the state at every step.

Each of these is doable in plain Python, but many teams end up rebuilding the same machinery. [LangGraph](https://github.com/langchain-ai/langgraph) is a low-level orchestration library that provides it. Its graph model takes ideas from Pregel-style "superstep" processing: nodes that are ready run together in one step, then their updates are applied before the next step.

LangGraph is part of the LangChain ecosystem but doesn't require LangChain's higher-level abstractions. You can call any model or SDK inside a node.

## Core concepts

### State, nodes, edges

| Concept | What it is | In code |
|---|---|---|
| **State** | The shared data every node reads, usually a `TypedDict` (or Pydantic model / dataclass) | `class AgentState(MessagesState): steps: int` |
| **Node** | A function `state -> partial update` (a dict with some of the keys) | `builder.add_node("agent", agent)` |
| **Edge** | A fixed transition from one node to the next | `builder.add_edge("tools", "agent")` |
| **Conditional edge** | A function that looks at state and returns the next node name(s) | `builder.add_conditional_edges("agent", route)` |
| `START` / `END` | Virtual entry and exit nodes | `builder.add_edge(START, "agent")` |
| **Compile** | Validates the graph and returns a runnable with `invoke` / `stream` | `graph = builder.compile(checkpointer=...)` |

```mermaid
flowchart LR
    S([START]) --> A[agent]
    A -->|tool calls| T[tools]
    T --> A
    A -->|"step cap hit"| G[give_up]
    A -->|final answer| E([END])
    G --> E
```

This is the graph in project [`05-langgraph-basics`](/projects/05-langgraph-basics). Compare it with the stage 3 loop:

| Hand-written loop | LangGraph |
|---|---|
| `messages` list you append to | `messages` key with the `add_messages` reducer |
| `reply = llm(messages, tools)` | the `agent` node |
| `for call in reply.tool_calls: run(call)` | the `tools` node (prebuilt `ToolNode`) |
| `if not reply.tool_calls: return` | conditional edge to `END` |
| `for _ in range(max_steps)` | a `steps` counter in state + a route to `give_up`, with `recursion_limit` as backstop |
| Ad-hoc logging | `graph.stream(...)`, checkpoints, `get_state_history` |

### Reducers

Without a reducer, a node's update **overwrites** the key. With one, the reducer combines the old value and the update:

```python
from typing import Annotated, TypedDict
import operator
from langgraph.graph.message import add_messages

class State(TypedDict):
    messages: Annotated[list, add_messages]     # append, and replace by message id
    findings: Annotated[list[str], operator.add] # concatenate lists
    report: str                                  # last write wins
```

`MessagesState` (from `langgraph.graph`) is a ready-made state with a `messages` key using `add_messages`. Subclass it to add your own fields.

Reducers matter most for parallelism. If two nodes in the same superstep write a key that has no reducer, LangGraph raises `InvalidUpdateError`, because it can't know which value should win.

### Parallel fan-out and fan-in

**Static fan-out**: several edges leave one node, so the targets run in the same superstep. A list-source edge fans back in:

```python
for name in ["length", "numbers", "hedging"]:
    builder.add_edge(START, name)                      # fan-out
builder.add_edge(["length", "numbers", "hedging"], "join")  # fan-in: waits for all
```

**Dynamic fan-out with `Send`**: when the number of branches is only known at run time (one per document, one per subtopic), a conditional edge returns a list of `Send(node, input)` objects. Each one runs the node with its own input, and a reducer collects the results. This is LangGraph's map-reduce pattern and the basis of the orchestrator-workers pattern in [Workflow patterns](./workflow-patterns).

```python
from langgraph.types import Send

def fan_out(state):
    return [Send("count_words", {"document": d}) for d in state["documents"]]

builder.add_conditional_edges(START, fan_out, ["count_words"])
```

### Command: update and route in one step

A node can return `Command(update={...}, goto="next_node")` instead of a dict. It changes state and picks the next node, so no separate conditional edge is needed. Annotate the return type (`-> Command[Literal["a", "b"]]`) so LangGraph can draw the graph. Don't also add a static edge from the same node, since static edges still fire.

### Prebuilt pieces

- `ToolNode` (from `langgraph.prebuilt`) runs every tool call in the last AI message and returns `ToolMessage`s. Pass `handle_tool_errors=True` to turn exceptions into error messages the model can read, instead of crashing the run.
- `tools_condition` is a ready-made router: go to `"tools"` if there are tool calls, otherwise `END`.
- A full prebuilt ReAct agent used to be `langgraph.prebuilt.create_react_agent`. In LangGraph v1 it's deprecated in favor of `create_agent` from `langchain.agents`, which builds a LangGraph graph for you. Write the graph yourself when you need custom nodes, routing, or state. Use the prebuilt agent when the standard loop is enough.

### Checkpointers and persistence

Compile with a checkpointer and LangGraph saves a **checkpoint** of the state after every superstep, grouped by a **thread** you name in the config:

```python
from langgraph.checkpoint.memory import InMemorySaver

graph = builder.compile(checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "user-42"}}
graph.invoke({"messages": [("user", "hi")]}, config)
graph.invoke({"messages": [("user", "and again")]}, config)   # continues the thread
graph.get_state(config)            # latest snapshot: values, next nodes
graph.get_state_history(config)    # every checkpoint, for debugging or time travel
```

| Checkpointer | Package | Use for |
|---|---|---|
| `InMemorySaver` | `langgraph` | Tests and demos (lost on restart) |
| `SqliteSaver` | `langgraph-checkpoint-sqlite` | Local development |
| `PostgresSaver` | `langgraph-checkpoint-postgres` | Production |

#### What a checkpoint contains

| Data | What it's for |
|---|---|
| State values | Your keys, such as `messages` and `steps` |
| Scheduling data | Channel versions, and which ones each node has seen. LangGraph uses them to work out which nodes run next |
| Ids and metadata | Thread id, checkpoint id, parent checkpoint, timestamp, source, and superstep number. They link checkpoints into a history |
| Pending writes | Stored alongside the checkpoint: interrupt payloads, resume values, and the output of nodes that finished before the superstep was complete |

**Anything outside the state is not saved**: local variables in a node, objects your tools change, or files on disk. After a restart, the messages can say a tool wrote something that no longer exists. Keep such data in the state or in durable storage.

Checkpoints are **short-term, per-thread** memory. For memory shared across threads (user preferences, learned facts), LangGraph has a separate **store** (`InMemoryStore`, passed as `compile(store=...)`). See [Agentic RAG and memory](./agentic-rag-memory).

### Interrupts: human in the loop

`interrupt(value)` inside a node pauses the run and surfaces `value` to the caller. The run resumes when you invoke the graph again with `Command(resume=...)` on the same thread. That resume value becomes the return value of `interrupt()`:

```python
from langgraph.types import interrupt, Command

def review(state):
    decision = interrupt({"question": "Approve?", "tool_calls": state["messages"][-1].tool_calls})
    return Command(goto="tools" if decision == "approve" else "agent")

paused = graph.invoke(inputs, config)          # paused["__interrupt__"] holds the payload
final = graph.invoke(Command(resume="approve"), config)
```

Two rules from the docs: interrupts **require a checkpointer and a thread id**, and on resume the node **restarts from its beginning**. So any code before `interrupt()` runs twice and must be safe to repeat. [Human-in-the-loop](./human-in-the-loop) covers when to ask and what to show.

### Limits

`recursion_limit` caps the number of supersteps per run and raises `GraphRecursionError` when exceeded. The default in recent versions is large (10,007 in LangGraph 1.2), so it's a safety net, not a budget. Set it per run (`{"recursion_limit": 50}` at the top level of the config) and enforce your own step, time, and cost budgets in state, as the project does. With a checkpointer, those counters carry over to the next turn on the same thread, so reset any per-turn budget when a new user message arrives.

## Code example

The heart of [`05-langgraph-basics`](/projects/05-langgraph-basics), the router and the wiring:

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

The project's tests drive this graph with a scripted chat model that returns `AIMessage`s with `tool_calls`. They cover the step cap, the recursion limit, tool errors, thread history, an approve/reject interrupt, and both fan-out styles, all offline.

## Common misconceptions

::: warning "LangGraph makes my agent smarter"
It changes how the control flow is expressed and adds persistence and pausing. The decisions are still the model's, and their quality still depends on context and tools. A bad prompt in a graph is still a bad prompt.
:::

::: warning "Every agent should be a graph"
For a single loop with a few tools, the 30-line version is easier to read and debug. Reach for a graph when you need branching, parallelism, durability, or interrupts, not before. See [Framework survey](./framework-survey).
:::

::: warning "recursion_limit is my step budget"
It counts supersteps (each node run in sequence counts, so one agent→tools round is two). It's also very large by default. Keep an explicit budget in state that ends the run cleanly with a message.
:::

::: warning "Code before interrupt() runs once"
On resume, the whole node runs again from the top. Sending an email or writing a file before `interrupt()` means doing it twice. Put side effects after the interrupt, or in a separate node.
:::

## Discussion questions

- Which parts of your stage 3 agent got simpler as a graph, and which got harder to follow?
- Where would context compaction live in this graph: in the `agent` node, a separate node, or a reducer?
- Design a graph for "research three subtopics in parallel, then write one report." Which keys need reducers?
- When would you choose `create_agent` over a hand-built `StateGraph`, and when the reverse?

## References

- LangGraph docs: [Overview](https://docs.langchain.com/oss/python/langgraph/overview), [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- [LangGraph v1 migration guide](https://docs.langchain.com/oss/python/migrate/langgraph-v1) (`create_react_agent` → `langchain.agents.create_agent`)
- [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) on GitHub
- Malewicz et al., [Pregel: a system for large-scale graph processing](https://research.google/pubs/pregel-a-system-for-large-scale-graph-processing/), SIGMOD 2010 (the superstep model LangGraph cites)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) (workflow patterns that map onto graphs)
