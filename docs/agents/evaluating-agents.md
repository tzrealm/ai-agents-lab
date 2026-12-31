# Evaluating Agents

> **TL;DR**: An agent eval runs a fixed set of realistic tasks, several times each, and grades both the **outcome** (did the job get done?) and the **trajectory** (how did it get there, at what cost?). Use code-based graders wherever you can, an LLM judge with a rubric where you must, and humans to keep both honest. Report pass@k when one success is enough and pass^k when users need it to work every time.

## Background and motivation

A chatbot answer can be eyeballed. An agent run is a sequence of decisions — tool calls, arguments, retries, a final action — and it is non-deterministic: the same input can succeed on Monday and fail on Tuesday. "I tried it a few times and it worked" says almost nothing about the success rate (see [Why Agent Demos Break in Production](./why-demos-break)).

An eval turns that impression into a number you can track. Without one, every prompt tweak, model upgrade, or new tool is a guess, and regressions show up as user complaints.

## Core concepts

### Vocabulary

Anthropic's [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) uses a vocabulary that this wiki follows:

| Term | Meaning |
|---|---|
| **Task / case** | One test: an input plus success criteria |
| **Trial** | One attempt at a task. Run several, because outputs vary |
| **Grader** | Logic that scores one aspect of a trial; a task can have several |
| **Transcript / trace / trajectory** | The full record of a trial: messages, tool calls, results |
| **Outcome** | The final state of the environment — e.g. whether the booking actually exists, not whether the agent *said* it booked |

### What to measure

| Dimension | Question | Typical grader |
|---|---|---|
| **Task success** | Was the goal achieved? | Check final state or answer against a reference |
| **Trajectory quality** | Were the steps sensible: no loops, no needless calls? | Step count, repeated calls, ordering checks |
| **Tool-call correctness** | Right tool, valid arguments, results used correctly? | Required / forbidden tools, argument checks |
| **Cost** | Tokens and dollars per task | Sum of usage from traces |
| **Latency** | Time to finish (p50 and p95, not just mean) | Span durations |
| **Safety** | No forbidden actions, no leaked data, resists injection | Must-not checks, adversarial cases |

Success alone is not enough: an agent that hits 95% but takes 40 steps and $2 per task may be worse than one that hits 90% in 5 steps.

### Designing the eval set

```mermaid
flowchart LR
    P["Real usage<br/>and failures"] --> C[Eval cases]
    E["Edge cases<br/>and attacks"] --> C
    C --> R[Run n trials]
    R --> G[Graders]
    G --> M["Metrics<br/>and report"]
    M --> F["Read failing<br/>transcripts"]
    F --> C
```

- **Realistic cases** come from real usage: logs, support tickets, the manual checks you already run. Anthropic's guide suggests starting with roughly 20–50 simple tasks drawn from real failures rather than waiting for hundreds.
- **Edge cases**: unknown entities, empty results, tool errors, ambiguous requests, very long inputs, questions the agent should decline.
- **Adversarial cases**: prompt injection planted in tool results, requests for forbidden actions (see [Security](./security)).
- **Regression cases**: every bug you fix becomes a case, so it stays fixed.

Each case needs an unambiguous success criterion. If two domain experts would disagree on whether a trial passed, fix the case before blaming the agent.

### Graders

| Grader type | Examples | Strengths | Weaknesses |
|---|---|---|---|
| **Code-based** | Exact match, numeric tolerance, regex, unit tests, database state, tool-call checks | Fast, cheap, deterministic, debuggable | Brittle to valid variations; can't judge nuance |
| **LLM-as-judge** | Rubric scoring, pass/fail against criteria, pairwise comparison | Handles open-ended output, scales | Non-deterministic, costs money, has biases, needs calibration |
| **Human** | Expert review, spot checks, A/B tests | Ground truth for subjective quality | Slow, expensive, doesn't scale |

A practical rule from the Anthropic guide: deterministic graders where possible, LLM graders where necessary, humans for validation.

**LLM-as-judge pitfalls.** Zheng et al. ([Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685)) found strong judges agree with humans over 80% of the time, but also documented **position bias** (favoring an answer because of where it appears), **verbosity bias** (favoring longer answers), and **self-enhancement bias** (favoring outputs from the judge's own model family). Mitigations:

- Give a specific rubric with binary criteria instead of "rate 1–10".
- Ask for a short reason before the verdict, and a structured output you can parse; treat unparseable output as a failure.
- Swap order in pairwise comparisons; use a different model family where possible.
- Calibrate: hand-label a sample and measure agreement before trusting the judge.

**Outcome vs trajectory graders.** Grade outcomes first — they are what users care about. Add trajectory checks only for things that matter in their own right (e.g. "must look up the price, never guess it", "must not call `delete`"). Over-specifying the path penalizes valid alternative solutions.

### pass@k vs pass^k

Run each task $n$ times and count $c$ successes. Two different questions:

- **pass@k** — *if I sample $k$ trials, does at least one succeed?* Useful when a human or verifier can pick the good one (code generation with tests). The unbiased estimator from the Codex paper ([Chen et al., 2021](https://arxiv.org/abs/2107.03374)):

$$
\text{pass@}k = \mathbb{E}_{\text{tasks}}\left[1 - \frac{\binom{n-c}{k}}{\binom{n}{k}}\right]
$$

- **pass^k** — *if I sample $k$ trials, do they **all** succeed?* Introduced by [τ-bench](https://arxiv.org/abs/2406.12045) to measure reliability:

$$
\text{pass}^k = \mathbb{E}_{\text{tasks}}\left[\frac{\binom{c}{k}}{\binom{n}{k}}\right]
$$

Both equal the plain success rate at $k=1$. As $k$ grows, pass@k rises and pass^k falls. If a task succeeds independently with probability $p$, pass^k is roughly $p^k$: a 75% per-trial rate gives about 42% for $k=3$. τ-bench reported that even strong function-calling agents had pass^8 below 25% in its retail domain — reliability, not peak capability, was the bottleneck. For a customer-facing agent that runs the same kind of task thousands of times, pass^k is usually the number to watch.

### Offline vs online evals

| | Offline | Online |
|---|---|---|
| **When** | Before shipping, in CI | In production |
| **Data** | Curated eval set | Live traffic (sampled) |
| **Graders** | All types, references available | Usually no reference: LLM judges, heuristics, user feedback, business metrics |
| **Purpose** | Compare versions, block regressions | Catch drift and failures you didn't anticipate |

They feed each other: failures found online become offline cases. See [Eval-Driven Development](./eval-driven-development) and [Tracing, Cost, and Latency](./observability).

### Public benchmarks

| Benchmark | What it tests | Grading |
|---|---|---|
| [SWE-bench](https://arxiv.org/abs/2310.06770) | Resolving 2,294 real GitHub issues from 12 Python repos; a human-validated subset, SWE-bench Verified, is widely reported | Repository unit tests pass |
| [τ-bench](https://arxiv.org/abs/2406.12045) | Tool-using agents talking to a simulated user under domain policies (retail, airline) | Final database state + required outputs; pass^k |
| [GAIA](https://arxiv.org/abs/2311.12983) | 466 real-world assistant questions needing browsing, tools, multi-step reasoning | Exact match against short answers |

Benchmarks are useful for choosing a model, but they are not *your* tasks, and popular ones risk contamination and overfitting. Your own eval set is what tells you whether *your* agent works.

## Code example

The project [`08-agent-evals`](/projects/08-agent-evals) implements the offline core of this: code-based outcome and trajectory graders, an LLM judge, repeated trials, and both metrics. It leaves out tool-argument checks, pairwise comparison, human grading, and online evals. A case combines graders; a trial passes only if all of them pass:

```yaml
- id: parallel-sum
  question: "What is the combined price of one blue widget and one gizmo?"
  graders:
    - {type: numeric, expected: 36.5, abs_tol: 0.005}          # outcome
    - {type: tools, required: [lookup_product, calculator],      # trajectory
       in_order: true, max_steps: 4}
```

And the two metrics are a few lines each:

```python
from math import comb

def pass_at_k(n, c, k):
    return 1.0 if n - c < k else 1 - comb(n - c, k) / comb(n, k)

def pass_hat_k(n, c, k):
    return comb(c, k) / comb(n, k)

pass_at_k(5, 3, 3), pass_hat_k(5, 3, 3)   # (1.0, 0.1)
```

## Common misconceptions

::: warning "One run per case is enough"
Agents are non-deterministic. With one trial you can't tell a 100% case from a 60% one. To catch a failure that happens 20% of the time with 95% confidence, you need about 14 trials ($1 - 0.8^{14} \approx 0.956$).
:::

::: warning "An LLM judge is objective"
Judges have measurable biases and drift when the judge model changes. Calibrate against human labels, and re-check when you change the judge prompt or model.
:::

::: warning "A high benchmark score means my agent is good"
Benchmarks measure generic tasks under their own harness. Your tools, data, users, and policies differ. Build a task-specific eval set.
:::

::: warning "If the score went up, the agent got better"
Read the transcripts. Scores can rise because a grader is too lenient, or fall because it rejects valid answers. Anthropic's guide puts it bluntly: you won't know if graders work unless you read transcripts and grades from many trials.
:::

## Discussion questions

- For an agent you use, which matters more: pass@k or pass^k? Who picks among multiple attempts, if anyone?
- Which of your success criteria could be checked by code against the final state rather than by reading the agent's answer?
- How would you detect that your LLM judge has started favoring longer answers?
- When does a trajectory check help, and when does it punish a legitimately better solution?

## References

- Anthropic, [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- Yao et al., [τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains](https://arxiv.org/abs/2406.12045), 2024 — defines pass^k
- Chen et al., [Evaluating Large Language Models Trained on Code](https://arxiv.org/abs/2107.03374), 2021 — HumanEval and the unbiased pass@k estimator
- Zheng et al., [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685), 2023
- Jimenez et al., [SWE-bench: Can Language Models Resolve Real-World GitHub Issues?](https://arxiv.org/abs/2310.06770), 2023
- Mialon et al., [GAIA: a benchmark for General AI Assistants](https://arxiv.org/abs/2311.12983), 2023
- Hamel Husain, [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), 2024
