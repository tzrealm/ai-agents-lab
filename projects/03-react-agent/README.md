# 03-react-agent

> A ReAct agent from scratch in pure Python: an agent loop with step/time/token budgets and loop detection, a todo-list planning tool, short-term memory, and two-stage context compaction.

- **Related articles**:
  - [The Agent Loop and ReAct](../../docs/agents/agent-loop-react.md) · [中文](../../docs/zh/agents/agent-loop-react.md)
  - [Context, State, and Memory](../../docs/agents/context-state-memory.md) · [中文](../../docs/zh/agents/context-state-memory.md)
  - [Context Engineering](../../docs/agents/context-engineering.md) · [中文](../../docs/zh/agents/context-engineering.md)
  - [Context Compaction](../../docs/agents/context-compaction.md) · [中文](../../docs/zh/agents/context-compaction.md)
  - [Planning, Reflection, and Loop Engineering](../../docs/agents/planning-reflection-loops.md) · [中文](../../docs/zh/agents/planning-reflection-loops.md)
  - Companion walkthrough: [docs/projects/03-react-agent.md](../../docs/projects/03-react-agent.md) · [中文](../../docs/zh/projects/03-react-agent.md)
- **Prerequisites**: a basic tool-calling loop (stage 2), Python 3.11+, [uv](https://docs.astral.sh/uv/)
- **Learning goals**:
  - [ ] Implement reason → act → observe with native tool calling, sending all tool results back in one message
  - [ ] Stop the loop for the right reasons: final answer, step/time/token budget, repeated calls, `max_tokens`, `refusal`
  - [ ] Give the agent an explicit plan with a `todo_write` tool
  - [ ] Compact the history when it grows: clear old tool results first, then summarize while keeping recent turns verbatim
  - [ ] Test all of the above deterministically with a scripted fake LLM

## Layout

| File | What it does |
|---|---|
| `llm.py` | `LLMResponse`, a deterministic `ScriptedLLM` / `RepeatLLM`, and an optional `AnthropicLLM` |
| `tools.py` | Tool registry, safe calculator, in-memory file system, `TodoList` (`todo_write`) |
| `memory.py` | `ShortTermMemory`, `Compactor` (clear → summarize), deterministic and LLM summarizers |
| `agent.py` | The agent loop with `Budget` and `LoopDetector` |
| `react_text.py` | A text-parsed ReAct parser (`Thought:` / `Action:`), for contrast with native tool calling |
| `main.py` | Demo: plan, read notes (with one recoverable error), compute, write a file, compact |

## Run

```bash
cd projects/03-react-agent
uv sync
uv run python main.py                  # scripted fake LLM, offline, deterministic
uv run python main.py --compact-at 500 # compact more aggressively and watch the trace
uv run pytest
```

Optional: run against a real model (the fake provider is always the default):

```bash
export ANTHROPIC_API_KEY=...           # never commit keys
export AGENT_MODEL=claude-opus-5-5     # optional; this is the default
uv run python main.py --provider anthropic   # or AGENT_PROVIDER=anthropic
```

With the real provider the summarizer is `LLMSummarizer`, which calls the same model to write the summary.

No API key? See [Running Projects with a Local Model (Ollama)](../../docs/projects/local-models.md) · [中文](../../docs/zh/projects/local-models.md).

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Default demo (`--compact-at 900`) | Two "cleared" passes, then one "summarized" pass; task still completes |
| | `--compact-at 700` | Compacts almost every step: the summary plus the kept tail is already near the threshold ("thrashing") |
| | | |

## Questions to explore

- The demo thrashes at low thresholds. Would a separate *target* size (compact down to 50% of the threshold) fix it? What does that cost?
- Which facts does `DeterministicSummarizer` lose that an LLM summary would keep, and vice versa?
- Loop detection only catches *identical* calls. How would you detect an agent alternating between two calls, or paging through results forever?
- The todo list is pinned into the summary. What else should survive compaction verbatim?
- Run the real provider with `max_steps=3`. Does the model notice the budget? Should the budget be stated in the system prompt?
