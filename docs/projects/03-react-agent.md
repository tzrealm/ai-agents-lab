# Project: 03-react-agent

> **What you'll build**: a ReAct agent from scratch in pure Python: a native tool-calling loop with step, time, and token budgets and loop detection, a `todo_write` planning tool, short-term memory, and two-stage context compaction. Everything is tested offline with a scripted fake LLM; a real model is optional.

- **Code**: [`projects/03-react-agent`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/03-react-agent)
- **Read first**: [The Agent Loop and ReAct](/agents/agent-loop-react), [Context, State, and Memory](/agents/context-state-memory), [Context Engineering](/agents/context-engineering), [Context Compaction](/agents/context-compaction), [Planning, Reflection, and Loop Engineering](/agents/planning-reflection-loops)

## How to run

```bash
cd projects/03-react-agent
uv sync
uv run python main.py                  # scripted fake LLM: offline and deterministic
uv run python main.py --compact-at 500 # compact more aggressively
uv run pytest
```

To try a real model (optional; the fake provider is the default):

```bash
export ANTHROPIC_API_KEY=...                 # never commit keys
export AGENT_MODEL=claude-opus-5-5           # optional; this is the default
uv run python main.py --provider anthropic   # or AGENT_PROVIDER=anthropic
```

No API key? See [Running Projects with a Local Model (Ollama)](/projects/local-models).

## Architecture

```mermaid
flowchart LR
    M[main.py] --> A[Agent.run]
    A --> B{"Budgets OK?"}
    B -->|no| X[Stop + status]
    B -->|yes| C[Compactor]
    C --> L[LLM.complete]
    L --> D{"Tool calls?"}
    D -->|no| F[Final answer]
    D -->|yes| G[LoopDetector]
    G --> T[ToolRegistry]
    T --> H[ShortTermMemory]
    H --> B
```

| Module | Responsibility |
|---|---|
| `llm.py` | `LLMResponse`; `ScriptedLLM` and `RepeatLLM` fakes; optional `AnthropicLLM` |
| `tools.py` | `ToolRegistry`, safe calculator, in-memory file system, `TodoList` |
| `memory.py` | `ShortTermMemory`, `Compactor`, `DeterministicSummarizer`, `LLMSummarizer` |
| `agent.py` | `Budget`, `LoopDetector`, and the loop in `Agent.run` |
| `react_text.py` | Text-parsed ReAct, for contrast with native tool calling |

## Walkthrough

### 1. One normalized model turn

Both providers return an `LLMResponse`. Its `content` is appended to the history *verbatim* as the assistant turn, and `stop_reason` drives the loop.

<<< @/../projects/03-react-agent/llm.py#response

### 2. Tools turn errors into feedback

`execute` never raises for tool-level problems. Unknown tools, bad arguments, and `ToolError`s all come back as `(message, is_error=True)`, so the model can read the error and recover.

<<< @/../projects/03-react-agent/tools.py#registry

### 3. The todo tool

The model always sends the full list. The tool validates statuses, allows at most one `in_progress` item, and leaves the list unchanged on invalid input.

<<< @/../projects/03-react-agent/tools.py#todo

### 4. Budgets and loop detection

Budgets bound steps, wall-clock time, and total tokens. The loop detector counts identical calls. At `warn_at` it skips the call and returns an error to the model. At `stop_at` it ends the run.

<<< @/../projects/03-react-agent/agent.py#budget

<<< @/../projects/03-react-agent/agent.py#loop_detector

### 5. The loop

The core of the project. Notice the order: check budgets → maybe compact → call the model → append → branch on `stop_reason` → run *all* tools → send *all* results in *one* user message.

<<< @/../projects/03-react-agent/agent.py#run

### 6. Two-stage compaction

Stage 1 clears old tool results. Stage 2 folds older turns into a summary while keeping the recent tail verbatim. The tail always starts with an assistant message, so tool call/result pairs are never split and roles still alternate. The original task and the current todo list are pinned into the summary message.

<<< @/../projects/03-react-agent/memory.py#compactor

The deterministic summarizer turns the folded turns into structured notes (actions and results, failed calls, last reasoning) without a model call. That keeps tests exact. With the real provider, `main.py` uses `LLMSummarizer` instead.

<<< @/../projects/03-react-agent/memory.py#deterministic_summarizer

### 7. The real provider

The Anthropic wrapper follows the manual tool-use pattern: send `system`, `tools`, and `messages`; return `response.content` unchanged so it can be appended as the assistant turn.

<<< @/../projects/03-react-agent/llm.py#anthropic

### 8. Contrast: text-parsed ReAct

How the original ReAct prompts were parsed. Try feeding it slightly malformed output and see how easily it breaks.

<<< @/../projects/03-react-agent/react_text.py#parse

## What the tests cover

| Test file | Checks |
|---|---|
| `tests/test_agent.py` | Final answer ends the loop; parallel results go back in one message with matching ids; tool errors are fed back; step, time (injected clock), and token budgets; loop detection warns then stops; `max_tokens` and `refusal` stop without running tools; the demo runs end to end |
| `tests/test_memory.py` | No compaction under threshold; stage 1 clears only old results; stage 2 keeps the tail verbatim, alternates roles, and pins the task and notes; recompaction merges summaries; `LLMSummarizer` sends the transcript |
| `tests/test_tools.py` | Calculator safety; registry error handling; file system; todo validation; text-ReAct parsing |

## Exercises

1. **Fix thrashing.** Run `uv run python main.py --compact-at 700` and watch compaction fire on almost every step. Add a `target_tokens` setting so compaction shrinks history well below the trigger.
2. **Smarter loop detection.** Detect an agent alternating between two calls (A, B, A, B...). Write the test first.
3. **Finish only when the plan is done.** If the model gives a final answer while todos are still pending, send it back once with a reminder. What can go wrong?
4. **Add a check loop.** Add a `validate_summary` tool that checks `summary.txt` against the notes, and require it to pass before finishing ([loop engineering](/agents/planning-reflection-loops)).
5. **Real model.** Run with `--provider anthropic` and a small `--compact-at`. Compare the `LLMSummarizer` output with the deterministic one.
