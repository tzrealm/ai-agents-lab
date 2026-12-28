# Project: 06-research-assistant

> **What you'll build**: a research assistant in pure Python that combines the stage 6 patterns. An **orchestrator** plans subtasks for each question. **Research subagents** run them in parallel, each with its own fresh context and an offline `search_corpus` tool over a bundled mini corpus. A **writer** merges their condensed notes. An **evaluator-optimizer** loop critiques and revises the draft up to N rounds. A **human approval hook** runs before the report is finalized. Everything is tested offline with a deterministic fake LLM; real models are optional.

- **Code**: [`projects/06-research-assistant`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/06-research-assistant)
- **Read first**: [Single-Agent vs Multi-Agent](/agents/single-vs-multi-agent), [Orchestrator-Workers and Evaluator-Optimizer](/agents/orchestrator-evaluator), [Subagents and Context Isolation](/agents/subagents), [Human-in-the-Loop](/agents/human-in-the-loop)

## How to run

```bash
cd projects/06-research-assistant
uv sync
uv run python main.py                  # offline fake LLM; asks for approval in a terminal
uv run python main.py --yes            # auto-approve
uv run python main.py --yes --strict   # evaluator never approves: watch the round cap
uv run pytest
```

To try real models (optional; the fake provider is the default):

```bash
export ANTHROPIC_API_KEY=...               # never commit keys
export AGENT_MODEL=claude-opus-5-5         # lead: planner, writer, evaluator (default)
export WORKER_MODEL=claude-sonnet-5-5      # research subagents (default)
uv run python main.py --provider anthropic "How do evaluator loops decide when to stop?"
```

Real models search the same offline corpus, so answers are limited to what's in `corpus/`.

No API key? See [Running Projects with a Local Model (Ollama)](/projects/local-models).

## Architecture

```mermaid
flowchart TD
    Q[Question] --> P[Planner]
    P --> D[dispatch]
    D --> W1[Worker s1]
    D --> W2[Worker s2]
    D --> W3[Worker s3]
    W1 <--> S[(search_corpus)]
    W2 <--> S
    W3 <--> S
    W1 --> M[Writer: merge]
    W2 --> M
    W3 --> M
    M --> E{Evaluator}
    E -->|issues| R[Reviser]
    R --> E
    E -->|"approved / cap"| H{Human<br/>approval}
    H -->|yes| F[Final report]
    H -->|no| X[Rejected]
```

| Module | Responsibility |
|---|---|
| `llm.py` | Provider interface, `ask()` for single-turn calls, optional `AnthropicLLM` |
| `prompts.py` | System prompts and prompt builders for every role |
| `search.py` | TF-IDF search over `corpus/*.md`, exposed as the `search_corpus` tool |
| `worker.py` | One research subagent: a manual tool-calling loop with a fresh context |
| `orchestrator.py` | `plan_subtasks`, `dispatch`, `merge_findings`, `run_research` |
| `evaluator.py` | `evaluate`, `parse_critique`, and the `refine` loop |
| `approval.py` | `auto_approve`, `auto_deny`, `console_approval` |
| `fake_llm.py` | `FakeResearchLLM` (plays every role) and `ScriptedLLM` (replays responses) |

## Walkthrough

### 1. A provider the loop can treat like the real API

Every provider returns an object with `.content` (blocks with a `.type`) and `.stop_reason` — the Messages API shape. The real provider passes `model`, `max_tokens`, `system`, `messages`, and (when present) `tools`, nothing else:

<<< @/../projects/06-research-assistant/llm.py#anthropic

### 2. A small offline search tool

The tool definition is what the model sees; `run_search_tool` validates input and returns `[doc-id] Title: snippet` lines so workers can cite sources.

<<< @/../projects/06-research-assistant/search.py#tool

### 3. The worker prompt is the subagent's whole world

The worker sees nothing but this: objective, suggested query, output format, and boundaries.

<<< @/../projects/06-research-assistant/prompts.py#worker_prompt

### 4. The worker loop: isolated context, one scoped tool

Each worker starts a **new** message list. Every tool call in a turn is executed and **all** results go back in **one** user message. The loop handles `end_turn`, `max_tokens`, `refusal`, and a turn cap; unknown tools and an exhausted search budget come back as `is_error` results instead of exceptions.

<<< @/../projects/06-research-assistant/worker.py#loop

### 5. Parallel dispatch

Workers run on a thread pool. A crashed worker becomes a failed `WorkerResult`, and results come back in plan order so runs are reproducible.

<<< @/../projects/06-research-assistant/orchestrator.py#dispatch

### 6. The evaluator-optimizer loop

The evaluator returns `{"approved": ..., "issues": [...]}`. The loop stops when the draft is approved, when the round cap is reached (without a pointless final revision), or when a revision changes nothing.

<<< @/../projects/06-research-assistant/evaluator.py#refine

### 7. Human approval

Before anything is finalized, a hook gets the draft, sources, round count, and open issues. The console version prints a review summary; tests use `auto_approve` / `auto_deny`.

<<< @/../projects/06-research-assistant/approval.py#console

### 8. Putting it together

<<< @/../projects/06-research-assistant/orchestrator.py#research

## What the tests check

| Test file | Checks |
|---|---|
| `test_search.py` | Corpus loads; relevant docs rank first; deterministic; tool errors |
| `test_worker.py` | Search → cited notes; all tool results in one user message; unknown tool → `is_error`; search budget; refusal; turn cap; `max_tokens` |
| `test_evaluator.py` | JSON parsing fallback; loop stops on approval; round cap with a strict evaluator; uncited bullets are flagged |
| `test_orchestrator.py` | Plan parsing; workers truly run in parallel (a `threading.Barrier` only passes if all run at once); failure isolation; each worker's context holds only its own subtask; no raw tool results reach the writer; approve and deny paths; open issues shown to the reviewer |

## Exercises

1. **Re-plan on rejection**: when the human rejects with feedback, pass the feedback to the reviser (or the planner) and ask again, with a cap on human rounds.
2. **Track cost**: count input/output tokens per role with the real provider (the Anthropic response has a `usage` field) and print a per-run breakdown. How does it change with `max_subtasks`?
3. **A deterministic gate**: move the "every bullet has a citation" check out of the LLM evaluator into plain code that runs first.
4. **Best-of-rounds**: when the cap is hit, return the draft with the fewest issues instead of the last one.
5. **Async version**: rewrite `dispatch` with `asyncio` and the SDK's async client. What changes, and what doesn't?
