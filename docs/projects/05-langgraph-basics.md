# 05 · LangGraph Basics

> **What you'll build**: the stage 3 ReAct agent rebuilt as a LangGraph `StateGraph`. It has an agent node, the prebuilt `ToolNode`, a conditional edge, a step cap with `recursion_limit` as a backstop, an optional human-approval interrupt, and a checkpointer. Two small graphs show fan-out / fan-in with static edges and with `Send`. Everything is tested offline with a scripted chat model.

- **Read first**: [LangGraph in depth](/agents/langgraph), [The agent loop and ReAct](/agents/agent-loop-react) (the hand-written version)
- **Source**: `projects/05-langgraph-basics/` in the repo
- **Stage**: [Stage 5 · Tool ecosystem & frameworks](/roadmap)

## Run it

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

The default demo first prints the compiled graph as Mermaid (`graph.get_graph().draw_mermaid()`), then streams node updates:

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

No API key? See [Running Projects with a Local Model (Ollama)](/projects/local-models).

## Architecture

```mermaid
flowchart LR
    S([START]) --> A[agent]
    A -->|tool calls| R{"review?"}
    R -->|approved or<br/>not risky| T[tools]
    R -->|rejected| A
    T --> A
    A -->|"steps ≥ cap"| G[give_up]
    A -->|answer| E([END])
    G --> E
```

The `review` node only exists when you pass `require_approval`. Without it, `agent` routes straight to `tools`.

| File | Responsibility |
|---|---|
| `graph.py` | `AgentState`, nodes, router, `build_agent()` |
| `tools.py` | `read_file`, `write_file`, `calculator` as LangChain `@tool`s over an in-memory workspace |
| `fake_model.py` | `ScriptedChatModel`, a deterministic `BaseChatModel` |
| `fanout.py` | Static fan-out / fan-in and `Send` map-reduce |
| `main.py` | CLI, the scripted run, checkpointed state, fan-out demos |

## Walkthrough

### 1. State and reducers

`MessagesState` gives a `messages` key with the `add_messages` reducer, so each node's new messages are appended. `steps` has no reducer, so each update replaces it.

<<< @/../projects/05-langgraph-basics/graph.py#state

### 2. A fake model that can call tools

LangChain's built-in fake chat models don't implement `bind_tools`, which an agent needs. This one subclasses `BaseChatModel`, replays `AIMessage`s that carry `tool_calls`, and records every prompt. It returns a copy each time. `add_messages` assigns ids to messages in place, so reusing one object would *replace* an earlier turn instead of appending a new one. That bug is easy to hit and confusing to debug.

<<< @/../projects/05-langgraph-basics/fake_model.py#fake

### 3. Nodes and tools

The `agent` node is one model call plus a step count. Tools are ordinary LangChain tools bound to a workspace dict. `ToolNode(tools, handle_tool_errors=True)` executes them and turns exceptions into `ToolMessage(status="error")`, the same "errors are results" rule as stage 2.

<<< @/../projects/05-langgraph-basics/graph.py#nodes

<<< @/../projects/05-langgraph-basics/tools.py#tools

### 4. The conditional edge and the step cap

This function is the whole "should I continue?" logic of the stage 3 loop. Our cap ends the run cleanly with a message. `recursion_limit` is only a backstop, and it raises an exception.

<<< @/../projects/05-langgraph-basics/graph.py#router

<<< @/../projects/05-langgraph-basics/graph.py#wiring

### 5. Human approval with `interrupt()`

`review` pauses before risky calls. On resume the node runs again from the top, so nothing before `interrupt()` may have side effects. A rejection answers every pending tool call with a "Denied" `ToolMessage` and goes back to `agent`, so the model learns what happened. The node returns `Command(goto=...)`, and the `Command[Literal[...]]` annotation tells LangGraph the possible destinations.

<<< @/../projects/05-langgraph-basics/graph.py#review

### 6. Fan-out / fan-in

Three checks start from `START` in the same superstep and write to `findings`, whose `operator.add` reducer concatenates them. `join` waits for all three. Remove the reducer and LangGraph raises `InvalidUpdateError`.

<<< @/../projects/05-langgraph-basics/fanout.py#static

With `Send`, the number of branches comes from the data: one `count_words` task per document.

<<< @/../projects/05-langgraph-basics/fanout.py#send

## What the tests check

| Test | Property |
|---|---|
| `test_full_task_with_scripted_model` | End-to-end: file written, 4 steps, and the model saw tool output |
| `test_tool_errors_become_tool_messages` | A failing tool becomes an error `ToolMessage`; the run continues |
| `test_step_cap_stops_a_looping_model` | A model that never stops is cut off at `max_steps` with a message |
| `test_recursion_limit_is_a_backstop` | With a huge cap, `recursion_limit` raises `GraphRecursionError` |
| `test_interrupt_before_risky_tool[approve/reject]` | Run pauses at `review`, nothing written until resumed; reject sends "Denied" |
| `test_checkpointer_keeps_thread_history` | Two invocations on one `thread_id` share history |
| `test_static_fan_out_fan_in`, `test_send_map_reduce` | Parallel branches merge through reducers |
| `test_safe_eval_rejects_code` | The calculator never evaluates names or calls |

## Exercises

1. Replace `route_after_agent` with the prebuilt `tools_condition` and re-add the step cap. What do you lose?
2. Add a `compact` node that summarizes old messages when the history gets long (see [Context compaction](/agents/context-compaction)). Where should the edge into it come from?
3. Swap `InMemorySaver` for `SqliteSaver` (`langgraph-checkpoint-sqlite`), kill the process mid-run, and resume.
4. Print `graph.get_state_history(config)` after a run and find the checkpoint just before `write_file`.
5. Rebuild the agent with `langchain.agents.create_agent` and compare the graphs (`draw_mermaid()`).

Next: [Framework survey and how to choose](/agents/framework-survey), then stage 6, [Workflow patterns](/agents/workflow-patterns).
