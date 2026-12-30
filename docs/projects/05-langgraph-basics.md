# 05 · LangGraph Basics

> **What you'll build**: the stage 3 ReAct agent rebuilt as a LangGraph `StateGraph`. It has an agent node, the prebuilt `ToolNode`, a conditional edge, a step cap with `recursion_limit` as a backstop, an optional human-approval interrupt, and a checkpointer. Two small graphs show fan-out / fan-in with static edges and with `Send`. Everything is tested offline with a scripted chat model.

- **Read first**: [LangGraph in depth](/agents/langgraph), [The agent loop and ReAct](/agents/agent-loop-react) (the hand-written version)
- **Source**: `projects/05-langgraph-basics/` in the repo
- **Stage**: [Stage 5 · Tool ecosystem & frameworks](/roadmap)

## What you'll learn

The agent does the same job as in stage 3. What changes is how you express it:

| Hand-written loop | In this graph | Section |
|---|---|---|
| The growing `messages` list | A state key with the `add_messages` reducer | [1](#_1-state-and-reducers) |
| Call the model, run the tools | The `agent` node and the prebuilt `ToolNode` | [2](#_2-nodes-and-tools) |
| "Should I continue?" and the step limit | A conditional edge, a step cap, and `recursion_limit` | [3](#_3-the-conditional-edge-and-two-stops) |
| No equivalent: pause for a human | `interrupt()` plus a checkpointer | [4](#_4-human-approval-with-interrupt) |
| No equivalent: parallel branches | Static edges or `Send`, merged by a reducer | [5](#_5-fan-out-fan-in) |

## Run it

```bash
cd projects/05-langgraph-basics
uv sync
uv run python main.py     # scripted model, offline, deterministic
uv run pytest             # no network, no key
```

The demo first prints the compiled graph as Mermaid (`graph.get_graph().draw_mermaid()`), then streams node updates:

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

`trip.txt` and `summary.txt` never exist on disk. They are keys in a Python dict: `main.py` copies `WORKSPACE` into `files`, and the tools read and write that dict. It's gone when the program exits.

The demo ends with the two fan-out graphs. To use a real model instead of the script:

```bash
export ANTHROPIC_API_KEY=...          # never commit keys
uv sync --extra anthropic
uv run python main.py --provider anthropic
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
| `main.py` | CLI (`--max-steps`, `--approve`), the scripted run, checkpointed state, fan-out demos |

## Walkthrough

### 1. State and reducers

A node returns only the keys it wants to update, and a **reducer** decides how each update is merged. `MessagesState` gives a `messages` key with the `add_messages` reducer, so new messages are appended. `steps` has no reducer, so each update replaces it.

<<< @/../projects/05-langgraph-basics/graph.py#state

Each entry in `messages` is a LangChain message object, and its type says who produced it:

| Type | Produced by | In this project |
|---|---|---|
| `SystemMessage` | The developer | `SYSTEM_PROMPT`, added on every model call and not stored in state |
| `HumanMessage` | The user | `TASK` |
| `AIMessage` | The model | A final answer, or a request with `tool_calls` |
| `ToolMessage` | A tool | The result of one tool call |

`main.py` passes `("user", TASK)`. The `add_messages` reducer converts that tuple to a `HumanMessage`.

### 2. Nodes and tools

`graph.stream()` is the engine. It decides which node runs next, merges each update into the state, and saves checkpoints. The work itself happens inside the nodes: `agent` calls the model, and `ToolNode` calls the functions in `tools.py`. With `stream_mode="updates"`, the engine yields what each node returned, keyed by node name, instead of the full state. `main.py` prints those updates.

The `agent` node is one model call plus a step count. The checkpointer saves `steps` along with everything else, so the node restarts the count when it sees a new human message. Otherwise a long chat would use up the cap across turns.

<<< @/../projects/05-langgraph-basics/graph.py#nodes

Tools are ordinary LangChain tools bound to a workspace dict. `ToolNode(tools, handle_tool_errors=True)` executes them and turns exceptions into `ToolMessage(status="error")`, the same "errors are results" rule as stage 2.

<<< @/../projects/05-langgraph-basics/tools.py#tools

### 3. The conditional edge and two stops

This function is the whole "should I continue?" logic of the stage 3 loop:

<<< @/../projects/05-langgraph-basics/graph.py#router

The run is bounded twice:

- **`max_steps`** is our own cap on model calls per turn. It routes to `give_up`, which ends the run cleanly with a message. The model's last reply still has tool calls waiting, so `give_up` answers each one with "Not run". Model APIs usually expect a result for every tool call, and a missing one can make the next turn on that thread fail.
- **`recursion_limit`** is LangGraph's backstop. It raises `GraphRecursionError`.

<<< @/../projects/05-langgraph-basics/graph.py#wiring

### 4. Human approval with `interrupt()`

`review` pauses before risky calls, and the checkpointer keeps the state until someone resumes with `Command(resume=...)`. On resume the node runs again **from the top**, so nothing before `interrupt()` may have side effects.

A rejection answers every pending tool call with a "Denied" `ToolMessage` and goes back to `agent`, so the model learns what happened. The node returns `Command(goto=...)`, and the `Command[Literal[...]]` annotation tells LangGraph the possible destinations.

<<< @/../projects/05-langgraph-basics/graph.py#review

### 5. Fan-out / fan-in

**Static edges** fix the number of branches in code. Three checks start from `START` in the same superstep (a batch of nodes that run in parallel) and write to `findings`, whose `operator.add` reducer concatenates them. `join` waits for all three.

<<< @/../projects/05-langgraph-basics/fanout.py#static

**`Send`** takes the number of branches from the data: one `count_words` task per document.

<<< @/../projects/05-langgraph-basics/fanout.py#send

## How to test it

Work through three levels: run the automated tests, watch the behavior yourself, then break the code to see which test notices.

### Automated tests

`uv run pytest` needs no model because a scripted one stands in. LangChain's built-in fake chat models don't implement `bind_tools`, which an agent needs, so this one subclasses `BaseChatModel`, replays `AIMessage`s that carry `tool_calls`, and records every prompt:

<<< @/../projects/05-langgraph-basics/fake_model.py#fake

| Topic | Test | What it checks |
|---|---|---|
| Whole run | `test_full_task_with_scripted_model` | File written, 4 steps, and the model saw tool output |
| Tools | `test_tool_errors_become_tool_messages` | A failing tool becomes an error `ToolMessage`; the run continues |
| | `test_safe_eval_rejects_code` | The calculator never evaluates names or calls |
| Stopping | `test_step_cap_stops_a_looping_model` | A model that never stops is cut off at `max_steps` with a message |
| | `test_step_cap_restarts_on_each_turn` | Turns on one thread don't share the step budget |
| | `test_give_up_answers_pending_tool_calls` | Skipped tool calls each get a result, and none of them runs |
| | `test_recursion_limit_is_a_backstop` | With a huge cap, `recursion_limit` raises `GraphRecursionError` |
| Pause and memory | `test_interrupt_before_risky_tool[approve/reject]` | Nothing is written until resumed; reject sends "Denied" |
| | `test_checkpointer_keeps_thread_history` | Two invocations on one `thread_id` share history |
| Parallel | `test_static_fan_out_fan_in`, `test_send_map_reduce` | Branches merge through reducers |

Run one topic with `-k`, for example `uv run pytest -v -k interrupt`.

### Testing by hand

| # | Run | What you should see | Why test it |
|---|---|---|---|
| 1 | `uv run python main.py` | `agent` and `tools` alternate, then `Steps: 4, messages: 8` | Follow the loop through the graph |
| 2 | `uv run python main.py --max-steps 2` | `Not run: step limit reached.`, then `Stopped: reached the 2-step limit.` | The cap ends the run cleanly, without an exception |
| 3 | `uv run python main.py --approve`, answer `y` | A pause before `write_file`, then the file is written | The run resumes where it stopped |
| 4 | Same command, answer `n` | `Denied by the user.` and `summary.txt: None` | A rejected tool really doesn't run |

In step 4 the scripted model **still says** the summary is in `summary.txt`, because it replays fixed replies and can't react to the denial. Check the actual file, not the model's words. To see how a model responds to a denial, add `--provider anthropic`.

### Break it on purpose

Make one change, run `uv run pytest`, then undo it:

| Change | What fails | What it shows |
|---|---|---|
| `fanout.py`: change the type of `findings` to plain `list[str]` | `InvalidUpdateError` in `test_static_fan_out_fan_in` | Parallel writes to one key need a reducer |
| `graph.py`: set `handle_tool_errors=False` | `ValueError` in `test_tool_errors_become_tool_messages` | Without it, one bad tool call ends the whole run |
| `graph.py`: replace the `steps = 0 if new_turn else ...` line with `steps = state.get("steps", 0)` | `test_step_cap_restarts_on_each_turn` | Checkpointed state carries over to the next turn |
| `fake_model.py`: remove `.model_copy(deep=True)` | `test_step_cap_stops_a_looping_model` and `test_recursion_limit_is_a_backstop` | `add_messages` replaces a message that has the same id |

These tests check the **graph**: routing, limits, pausing, and merging. They don't tell you whether a real model picks good tools or gives good answers. That's the job of [evals](/agents/evaluating-agents).

## Common pitfalls

- **Returning the whole list to an `operator.add` key.** Return only the new items, or the old ones are duplicated.
- **Forgetting that a checkpointer saves every key.** Per-turn counters have to be reset for each turn.
- **Leaving tool calls unanswered.** Whether you stop early or reject a call, give every tool call a result.
- **Side effects before `interrupt()`.** They happen again on resume.
- **Reusing a message object.** `add_messages` assigns ids in place, so the reused object replaces the earlier message instead of adding one.

## Exercises

1. Replace `route_after_agent` with the prebuilt `tools_condition` and re-add the step cap. What do you lose?
2. Add a `compact` node that summarizes old messages when the history gets long (see [Context compaction](/agents/context-compaction)). Where should the edge into it come from?
3. Swap `InMemorySaver` for `SqliteSaver` (`langgraph-checkpoint-sqlite`), kill the process right after `write_file` runs, and resume by passing `None` as the input. The messages say the file was written, but is it still in `files`? Fix that (hint: [what a checkpoint contains](/agents/langgraph#what-a-checkpoint-contains)).
4. Print `graph.get_state_history(config)` after a run and find the checkpoint just before `write_file`.
5. Rebuild the agent with `langchain.agents.create_agent` and compare the graphs (`draw_mermaid()`).

Next: [Framework survey and how to choose](/agents/framework-survey), then stage 6, [Workflow patterns](/agents/workflow-patterns).
