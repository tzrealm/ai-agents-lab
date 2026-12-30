# 05-langgraph-basics

> The stage 3 ReAct agent rebuilt as a LangGraph `StateGraph`: an agent node, a prebuilt `ToolNode`, a conditional edge, an iteration cap, an optional human-approval interrupt, a checkpointer — plus fan-out / fan-in examples with static edges and `Send`.

- **Related articles**:
  - [LangGraph in Depth](../../docs/agents/langgraph.md) · [中文](../../docs/zh/agents/langgraph.md)
  - [Framework Survey and How to Choose](../../docs/agents/framework-survey.md) · [中文](../../docs/zh/agents/framework-survey.md)
  - [The Agent Loop and ReAct](../../docs/agents/agent-loop-react.md) · [中文](../../docs/zh/agents/agent-loop-react.md) (the hand-written version)
  - Companion walkthrough: [docs/projects/05-langgraph-basics.md](../../docs/projects/05-langgraph-basics.md) · [中文](../../docs/zh/projects/05-langgraph-basics.md)
- **Prerequisites**: project `03-react-agent`, Python 3.11+, [uv](https://docs.astral.sh/uv/)
- **Learning goals**:
  - [ ] Express the agent loop as state + nodes + edges, and know which part replaces which line of the hand-written loop
  - [ ] Use reducers (`add_messages`, `operator.add`) and understand why parallel branches need them
  - [ ] Bound the loop twice: your own step cap, and LangGraph's `recursion_limit` as a backstop
  - [ ] Pause and resume a run with `interrupt()` / `Command(resume=...)` and a checkpointer
  - [ ] Fan out statically (several edges) and dynamically (`Send`), then fan in
  - [ ] Test a LangGraph agent offline with a scripted chat model

## Layout

| File | What it does |
|---|---|
| `graph.py` | `AgentState`, the agent / tools / review / give_up nodes, the router, and `build_agent()` |
| `tools.py` | `read_file`, `write_file` (in-memory workspace), and a safe `calculator`, as LangChain tools |
| `fake_model.py` | `ScriptedChatModel`: a deterministic `BaseChatModel` that replays `AIMessage`s with tool calls |
| `fanout.py` | Static fan-out / fan-in (three checks → join) and `Send` map-reduce |
| `main.py` | Demo: prints the graph as Mermaid, streams the run, then runs the fan-out graphs |

## Run

```bash
cd projects/05-langgraph-basics
uv sync
uv run python main.py                 # scripted model, offline, deterministic
uv run python main.py --max-steps 2   # hit the step cap
uv run python main.py --approve       # ask before write_file runs
uv run pytest
```

For what to expect from each command, and small changes that make the tests fail, see [How to test it](../../docs/projects/05-langgraph-basics.md#how-to-test-it) · [中文](../../docs/zh/projects/05-langgraph-basics.md#怎么测试).

Optional: a real model via `langchain-anthropic` (the fake is always the default):

```bash
export ANTHROPIC_API_KEY=...          # never commit keys
export AGENT_MODEL=claude-opus-5-5    # optional; this is the default
uv sync --extra anthropic
uv run python main.py --provider anthropic
```

No API key? See [Running Projects with a Local Model (Ollama)](../../docs/projects/local-models.md) · [中文](../../docs/zh/projects/local-models.md).

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | `--max-steps 2` with a real model, then ask a follow-up on the same thread | |
| | `--approve` with a real model, and reject | Does it retry, work around the denial, or tell you? |
| | Remove `handle_tool_errors=True` from `ToolNode` and ask for a missing file | |
| | Replace `operator.add` on `findings` with no reducer | (Expect: `InvalidUpdateError` — two branches wrote one key in the same step) |

## Questions to explore

- Compared with `03-react-agent`, what did the graph give you for free, and what got harder to see?
- Where would you put context compaction in this graph: a node, or inside `agent`?
- `review` re-runs from the top on resume. What breaks if it had side effects before `interrupt()`?
- When would you use `langchain.agents.create_agent` instead of writing the graph yourself?
