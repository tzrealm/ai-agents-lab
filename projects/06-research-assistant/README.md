# 06 · Research Assistant

> An orchestrator that plans research subtasks, runs isolated research subagents in parallel over a small offline corpus, merges their notes, refines the draft with an evaluator loop, and asks a human before "publishing".

- **Related articles**:
  - [Orchestrator-Workers and Evaluator-Optimizer](../../docs/agents/orchestrator-evaluator.md) · [中文](../../docs/zh/agents/orchestrator-evaluator.md)
  - [Subagents and Context Isolation](../../docs/agents/subagents.md) · [中文](../../docs/zh/agents/subagents.md)
  - [Human-in-the-Loop](../../docs/agents/human-in-the-loop.md) · [中文](../../docs/zh/agents/human-in-the-loop.md)
  - Companion page: [docs/projects/06-research-assistant.md](../../docs/projects/06-research-assistant.md) · [中文](../../docs/zh/projects/06-research-assistant.md)
- **Prerequisites**: the tool-calling loop from stage 2 and the agent loop from stage 3
- **Learning goals**:
  - [ ] Plan subtasks dynamically (orchestrator-workers) instead of hard-coding them
  - [ ] Run subagents in parallel, each with its own fresh message list (context isolation)
  - [ ] Pass only condensed notes back to the lead, never raw tool output
  - [ ] Build an evaluator-optimizer loop with explicit stopping criteria (approved, round cap, no progress)
  - [ ] Put a human approval gate in front of the final, irreversible step

## How it works

```
question ─▶ planner ─▶ [s1, s2, s3] ─▶ workers in parallel (search_corpus tool)
                                            │ condensed notes
                                            ▼
            human approval ◀─ evaluator ⇄ reviser ◀─ writer (merge)
```

| File | What it does |
|---|---|
| `llm.py` | Provider interface, `ask()` helper, optional `AnthropicLLM` |
| `prompts.py` | System prompts and prompt builders for every role |
| `search.py` | TF-IDF search over `corpus/*.md`, exposed as the `search_corpus` tool |
| `worker.py` | One research subagent: a manual tool-calling loop with a fresh context |
| `orchestrator.py` | Plan → parallel dispatch → merge → refine → approval |
| `evaluator.py` | Critic + reviser loop with a round cap |
| `approval.py` | Approval hooks: auto-approve, auto-deny, console prompt |
| `fake_llm.py` | Deterministic fake LLM that plays every role (used by tests and the demo) |
| `corpus/` | Eight short original notes about agent design, used as the "web" |

## Run

```bash
cd projects/06-research-assistant
uv sync
uv run python main.py                 # offline demo; prompts for approval if run in a terminal
uv run python main.py --yes           # auto-approve
uv run python main.py --yes --strict  # evaluator never approves: watch the round cap stop the loop
uv run pytest
```

Optional real models (never commit keys):

```bash
export ANTHROPIC_API_KEY=...
export AGENT_MODEL=claude-opus-5-5      # planner, writer, evaluator (default)
export WORKER_MODEL=claude-sonnet-5-5   # research subagents (default)
uv run python main.py --provider anthropic "How do evaluator loops decide when to stop?"
```

The real models search the same offline corpus, so answers are limited to what is in `corpus/`.

No API key? See [Running Projects with a Local Model (Ollama)](../../docs/projects/local-models.md) · [中文](../../docs/zh/projects/local-models.md).

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Run with `--strict --max-rounds 1` vs `--max-rounds 5` | |
| | Set `max_workers=1` in `ResearchConfig` | Same output, sequential execution |
| | Remove `<boundaries>` from the worker prompt (real provider) | |

## Questions to explore

- What happens to answer quality and token usage when you raise `max_subtasks`?
- Should the evaluator see the workers' raw search results, or only the draft and the source ids?
- How would you resume after a human rejects the draft — revise with their feedback, or re-plan?
- Which worker failures should abort the whole run, and which can the writer work around?
