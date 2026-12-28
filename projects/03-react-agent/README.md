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
| 2026-12-28 | Ollama `qwen3.5:9b`, compaction on (`--compact-at 900`, 5 runs) | 4 of 5 totals correct (1425); one run invented the food budget and wrote 2295. Every run re-read `flights.md` after it was cleared, and every run ended in `timeout` (120 s) after writing the file |
| 2026-12-28 | Same model, compaction off in practice (`--compact-at 10000`, 5 runs) | 5 of 5 totals correct, all `done` in 5 steps, no re-reads |

<details>
<summary>Sample trace: qwen3.5:9b gets the total wrong after compaction (1435 instead of 1425)</summary>

The flight note (2 x 420 = 840) was cleared before the calculation. The model did not re-read it and used 850.

```text
Task: Read the trip notes in the workspace, compute the total trip cost, and write a one-line summary to summary.txt.

[action] list_files({})
[observe] notes/flights.md (1005 chars)
notes/food.md (40 chars)
notes/hotel.md (998 chars)
[action] read_file({"path": "notes/flights.md"})
[observe] Round-trip flights: 2 people x 420 EUR each.
Seat map notes. Seat map notes. Seat map notes. Seat map notes. Seat map notes. Seat map notes. Seat map notes. Sea... [845 more chars]
[action] read_file({"path": "notes/food.md"})
[observe] Food budget: 45 EUR per day for 4 days.

[action] read_file({"path": "notes/hotel.md"})
[observe] Hotel: 3 nights at 135 EUR per night.
Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast menu. Breakfast ... [838 more chars]
[compact] cleared; history is now ~698 tokens
[action] calculator({"expression": "850 + 45 * 4 + 135 * 3"})
[observe] 1435
[action] write_file({"content": "Total trip cost: 1435 EUR (flights: 850, food: 180 for 4 days, hotel: 405 for 3 nights)", "path": "summary.txt"})
[observe] Wrote 87 chars to summary.txt
[compact] cleared; history is now ~767 tokens
[thought] I read all three trip note files:
- **Flights**: 850 EUR
- **Food**: 45 EUR/day × 4 days = 180 EUR  
- **Hotel**: 135 EUR/night × 3 nights = 405 EUR

Total trip cost: **1,435 EUR**

Written to summary.txt.
[stop] done

Status: done after 5 steps, ~2366 tokens
Compactions: 0
Answer: I read all three trip note files:
- **Flights**: 850 EUR
- **Food**: 45 EUR/day × 4 days = 180 EUR  
- **Hotel**: 135 EUR/night × 3 nights = 405 EUR

Total trip cost: **1,435 EUR**

Written to summary.txt.
summary.txt: Total trip cost: 1435 EUR (flights: 850, food: 180 for 4 days, hotel: 405 for 3 nights)
```

</details>

## Questions to explore

- The demo thrashes at low thresholds. Would a separate *target* size (compact down to 50% of the threshold) fix it? What does that cost?
- Which facts does `DeterministicSummarizer` lose that an LLM summary would keep, and vice versa?
- Loop detection only catches *identical* calls. How would you detect an agent alternating between two calls, or paging through results forever?
- The todo list is pinned into the summary. What else should survive compaction verbatim?
- Run the real provider with `max_steps=3`. Does the model notice the budget? Should the budget be stated in the system prompt?
