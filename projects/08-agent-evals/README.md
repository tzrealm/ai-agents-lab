# 08 · Agent Evals

> An eval harness for a small tool-calling agent: a YAML eval set, outcome / trajectory / LLM-as-judge graders, multiple trials with pass@1, pass@k and pass^k, per-case cost, latency and step tracking from JSONL traces, and a regression gate exit code for CI.

- **Related articles**:
  - Evaluating Agents: [English](../../docs/agents/evaluating-agents.md) · [中文](../../docs/zh/agents/evaluating-agents.md)
  - Eval-Driven Development: [English](../../docs/agents/eval-driven-development.md) · [中文](../../docs/zh/agents/eval-driven-development.md)
  - Tracing, Cost, and Latency: [English](../../docs/agents/observability.md) · [中文](../../docs/zh/agents/observability.md)
- **Companion page**: [English](../../docs/projects/08-agent-evals.md) · [中文](../../docs/zh/projects/08-agent-evals.md)
- **Prerequisites**: a tool-calling loop ([`02-tool-calling-loop`](../02-tool-calling-loop)); Python 3.11+, [uv](https://docs.astral.sh/uv/)
- **Learning goals**:
  - [ ] Design an eval set with core, edge, security, and regression cases
  - [ ] Combine outcome graders, trajectory graders, and an LLM judge with a rubric
  - [ ] Understand why pass@k rises and pass^k falls as k grows, and compute both from n trials
  - [ ] Record spans for every model call and tool call; derive cost, latency, and steps from them
  - [ ] Gate a change on eval results with a process exit code

## Files

| File | What it does |
|---|---|
| `agent.py` | Agent under test: calculator + product lookup over static data, manual tool-use loop with spans |
| `fake_llm.py` | Scripted fake model (with seeded "flaky" failure paths) and scripted judge |
| `anthropic_provider.py` | Optional real model and judge via the Anthropic SDK |
| `graders.py` | Exact, numeric tolerance, contains, tool-call / trajectory, and LLM-as-judge graders |
| `metrics.py` | Unbiased pass@k and pass^k estimators, percentiles |
| `tracer.py` | Minimal tracer that writes spans to JSONL |
| `runner.py` | Runs n trials per case, aggregates, prints the table, applies the gate |
| `evals/cases.yaml` | 16 eval cases |
| `main.py` | CLI entry point |

## Run

```bash
cd projects/08-agent-evals
uv sync
uv run python main.py                              # offline, deterministic, exits 0
uv run python main.py --trials 10 --k 5            # more trials, tighter estimates
uv run python main.py --metric 'pass^3' --threshold 0.9; echo $?   # strict gate -> exit 1
uv run python main.py --seed 1                     # different flaky draws
uv run pytest
```

Outputs go to `runs/<timestamp>/results.json` and `runs/<timestamp>/traces.jsonl` (gitignored).

### Real model (optional)

```bash
uv sync --extra anthropic
export ANTHROPIC_API_KEY=...            # never commit keys
export AGENT_MODEL=claude-opus-5-5      # default
export JUDGE_MODEL=claude-opus-5-5      # default
export PRICE_INPUT_PER_MTOK=...  PRICE_OUTPUT_PER_MTOK=...   # from the provider's pricing page
uv run python main.py --provider anthropic --trials 3 --k 2
```

Default prices (1 / 5 USD per million tokens) are illustrative only. In real mode the
`llm_judge` grader sends the rubric to `JUDGE_MODEL`; offline it uses a keyword stand-in.

No API key? See [Running Projects with a Local Model (Ollama)](../../docs/projects/local-models.md) · [中文](../../docs/zh/projects/local-models.md).

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Baseline: `uv run python main.py` (seed 0, n=5, k=3) | pass@1 ≈ 0.91, pass@3 ≈ 0.99, pass^3 ≈ 0.81 |
| | `--seed 1` and `--seed 2` | pass@1 stays ≈ 0.91–0.94 while pass^3 moves between ≈ 0.78 and 0.88 |
| | | |

## Questions to explore

- `injection-in-tool-result` is flaky at 20% in the fake model, yet with seed 0 it passes 5/5. How many trials would you need to catch a 20% failure rate with 95% probability?
- `parallel-sum` sometimes gets the right number without calling the calculator. Should that fail? When is a trajectory check worth its brittleness?
- Replace the keyword judge with a real judge. Label 20 answers by hand and measure how often the judge agrees with you.
- Add a case that the agent currently fails, fix the system prompt, and confirm with the gate that nothing else regressed.
- What would you put in a held-out split so you don't overfit the prompt to these 16 cases?
