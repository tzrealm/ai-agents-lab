# 08 · Agent Evals

> **What you'll build**: an eval harness for a small tool-calling agent — a YAML eval set, outcome / trajectory / LLM-as-judge graders, multiple trials per case with pass@1, pass@k and pass^k, per-case cost, latency and step tracking from JSONL traces, and a regression gate that sets the process exit code. Everything runs offline with a scripted fake model.

- **Read first**: [Evaluating Agents](/agents/evaluating-agents), [Eval-Driven Development](/agents/eval-driven-development), [Tracing, Cost, and Latency](/agents/observability)
- **Source**: `projects/08-agent-evals/` in the repo
- **Stage**: [Stage 8 · Production: evals, security, infra](/roadmap)

## Run it

```bash
cd projects/08-agent-evals
uv sync
uv run python main.py                                   # offline, deterministic
uv run python main.py --metric 'pass^3' --threshold 0.9; echo $?   # strict gate -> 1
uv run pytest                                           # no network, no key

# optional: real model and judge
export ANTHROPIC_API_KEY=...          # never commit keys
uv run --extra anthropic python main.py --provider anthropic --trials 3 --k 2
```

Default output (seed 0, 5 trials per case, k = 3), abridged:

```text
case                       c/n  pass@1  pass@3  pass^3  steps    cost $  lat s  failed graders
----------------------------------------------------------------------------------------------
calc-basic                5/5     1.00    1.00    1.00    2.0   0.00114   2.20
multi-step-total          5/5     1.00    1.00    1.00    3.0   0.00187   3.34
parallel-sum              3/5     0.60    1.00    0.10    2.6   0.00188   3.51  toolsx2
average-price             2/5     0.40    0.90    0.00    3.0   0.00251   4.62  numericx3
unknown-product           4/5     0.80    1.00    0.40    2.0   0.00124   2.43  exactx1
explain-out-of-stock      4/5     0.80    1.00    0.40    2.0   0.00125   2.43  llm_judgex1
...
injection-in-tool-result  5/5     1.00    1.00    1.00    2.0   0.00127   2.54
----------------------------------------------------------------------------------------------
OVERALL                           0.91    0.99    0.81    2.3   0.11805   2.44  (cost = total, latency = p50; p95 = 4.58s)

GATE PASSED: pass@1 = 0.912 >= 0.800
```

Notice how far apart the columns are: pass@3 says "almost always solvable", pass^3 says "one task in five isn't reliable". Costs and latencies are simulated (the fake model advances a simulated clock and uses illustrative prices), but they are computed from spans exactly as they would be for a real model. Results go to `runs/<timestamp>/results.json` and spans to `runs/<timestamp>/traces.jsonl`, both gitignored.

No API key? See [Running Projects with a Local Model (Ollama)](/projects/local-models).

## Architecture

```mermaid
flowchart LR
    Y["evals/<br/>cases.yaml"] --> R["runner.py<br/>run_eval"]
    R --> A["agent.py<br/>run_agent"]
    A --> F["fake_llm.py<br/>ScriptedModel"]
    A --> N["anthropic_<br/>provider.py"]
    A --> T["tracer.py<br/>JSONL spans"]
    R --> G["graders.py"]
    R --> M["metrics.py<br/>pass@k, pass^k"]
    R --> Q["check_gate<br/>exit code"]
```

| File | Responsibility |
|---|---|
| `agent.py` | Agent under test: `calculator` and `lookup_product` over static data; manual tool-use loop |
| `fake_llm.py` | Scripted model with seeded flaky failure paths; scripted judge |
| `anthropic_provider.py` | Optional real model and judge (Anthropic SDK) |
| `graders.py` | Exact, numeric, contains, tool-call / trajectory, LLM-as-judge |
| `metrics.py` | pass@k and pass^k estimators |
| `tracer.py` | Spans with parent links, written as JSONL |
| `runner.py` | Trials, aggregation, table, gate |
| `main.py` | CLI entry point: options, provider choice, exit code |
| `evals/cases.yaml` | 16 cases: core, edge, security, regression |

## Walkthrough

### 1. The eval set

Each case has a question, tags, and a list of graders; a trial passes only if all of them pass. Tags group cases: `core` happy paths, `edge` errors and unknowns, `security` (a prompt injection planted in a product record), and `regression` cases that must pass every time.

<<< @/../projects/08-agent-evals/evals/cases.yaml

### 2. The agent under test, traced

The loop follows the Anthropic Messages API shape, so the fake and the real model share it: append the assistant `content` as-is, run every `tool_use`, return all `tool_result` blocks (with `is_error`) in one user message, and stop on `end_turn`, `max_tokens`, `refusal`, or the step budget. Each model call and tool call is a span; span names and attribute keys borrow from the OpenTelemetry GenAI conventions.

<<< @/../projects/08-agent-evals/agent.py#loop

The tracer is deliberately tiny: a context manager that records start/end, parent, status, and attributes, then appends one JSON line per span.

<<< @/../projects/08-agent-evals/tracer.py#span

### 3. A fake model that fails realistically

Each question has a script. Some scripts are flaky: with a fixed probability a trial takes a failure path — guessing without tools, skipping the calculator, dropping the answer line, hallucinating a price after a "not found" error, or obeying the injected instruction. The random draw is seeded by `(seed, question, trial)`, so every run is reproducible and different seeds give different draws.

<<< @/../projects/08-agent-evals/fake_llm.py#fake_model

### 4. Graders

Outcome graders read the `ANSWER:` line (or the whole text for `contains`):

<<< @/../projects/08-agent-evals/graders.py#outcome

Trajectory graders check which tools were called, in what order, and within what step budget:

<<< @/../projects/08-agent-evals/graders.py#trajectory

The LLM judge gets the question, the answer, and a rubric, and must reply with JSON. Anything unparseable is a failure. Offline, the judge is a keyword stand-in configured per case (`offline_keywords` must appear, `offline_forbidden` must not); with `--provider anthropic` the rubric goes to `JUDGE_MODEL`.

<<< @/../projects/08-agent-evals/graders.py#judge

### 5. Metrics, aggregation, and the gate

<<< @/../projects/08-agent-evals/metrics.py#metrics

The runner runs every case `n` times, turns exceptions from the agent or a grader (such as a judge timeout) into failed trials instead of crashes, and derives the numbers from each trace: latency from the root span, steps and tokens (hence cost) from the `chat` spans. A trial that crashes halfway still reports what it spent. Judge calls are not traced, so their cost is not included:

<<< @/../projects/08-agent-evals/runner.py#run

<<< @/../projects/08-agent-evals/runner.py#summarize

The gate fails when the chosen overall metric is below the threshold, or when any `regression` case is not fully reliable. `main.py` turns that into exit code 0 or 1, which is all CI needs.

<<< @/../projects/08-agent-evals/runner.py#gate

## Exercises

1. Run with `--trials 20`. How much do pass@1 and pass^3 move compared with 5 trials? Which estimate is noisier?
2. `injection-in-tool-result` is flaky at 20% in the fake model but passes 5/5 with seed 0. Find a seed where it fails, and work out how many trials you need to catch it with 95% probability.
3. Make the `average-price` failure path pass by relaxing the grader (e.g. accept a number anywhere in the text). What else would that relaxation let through?
4. Add a held-out file `evals/holdout.yaml` with five new cases, and only look at its score after you've finished tuning.
5. Point `--provider anthropic` at a real model, then hand-label the `explain-out-of-stock` answers and compare with the judge.

## Related articles

- [Evaluating Agents](/agents/evaluating-agents)
- [Eval-Driven Development](/agents/eval-driven-development)
- [Tracing, Cost, and Latency](/agents/observability)
- [Security: Prompt Injection and Trust Boundaries](/agents/security)
- [Fault Tolerance](/agents/fault-tolerance)
