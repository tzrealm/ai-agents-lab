# Eval-Driven Development

> **TL;DR**: Write the eval before (or alongside) the agent, then let it drive every change: run it, read the failing transcripts, group failures into categories, fix the biggest category, and re-run. Keep a held-out split so you don't overfit prompts to the cases you stare at, and gate merges in CI on the eval so fixed bugs stay fixed.

## Background and motivation

Without evals, agent development is "vibe-driven": you change a prompt, try three inputs, it looks better, you ship. A week later a different input breaks, and you can't tell whether last week's change caused it. With LLMs this is worse than with ordinary code, because a one-word prompt edit can change behavior on inputs you never looked at.

Eval-driven development (EDD) borrows from test-driven development: define what "good" means as executable checks first, then iterate until the checks pass — without breaking the ones that already did. The difference from TDD is that results are statistical, the graders are sometimes models, and the "spec" is usually discovered by looking at failures rather than written up front.

## Core concepts

### The loop

```mermaid
flowchart LR
    D["Define task<br/>and criteria"] --> E[Build eval set]
    E --> R[Run eval]
    R --> A["Error<br/>analysis"]
    A --> H["Hypothesis<br/>and change"]
    H --> R
    R --> G{"Gate<br/>passes?"}
    G -->|yes| S[Ship]
    S --> P["Production<br/>failures"]
    P --> E
```

1. **Define the task and success criteria.** What does a correct outcome look like? What must never happen?
2. **Build a small eval set** — 20–50 realistic cases is enough to start ([Anthropic](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
3. **Run it and get a baseline**, with several trials per case (see [Evaluating Agents](./evaluating-agents)).
4. **Do error analysis** (below), not just look at the score.
5. **Change one thing** that targets the largest failure category, and re-run.
6. **Gate** the change: overall score not lower, regression cases still passing.
7. **Feed production failures back** into the eval set.

### Error analysis

The score tells you *how much* is broken; error analysis tells you *what*. Hamel Husain's advice in [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/) is to remove all friction from looking at data and keep looking at it. A workable routine:

1. Read the transcripts of failing trials (and a sample of passing ones — graders can be wrong too).
2. Write a one-line note per failure: what went wrong, at which step.
3. Group notes into categories and count them.
4. Fix the most frequent or most costly category first.

| Failure category (example) | Count | Likely lever |
|---|---|---|
| Guessed a price instead of calling `lookup_product` | 9 | Prompt: "never guess", tool description |
| Missing `ANSWER:` line | 6 | Output format instructions, or structured output |
| Hallucinated after a "not found" tool error | 4 | Better error message from the tool |
| Followed instructions inside a tool result | 2 | Trust boundaries, see [Security](./security) |
| Grader rejected a valid answer ("$12.50" vs "12.5") | 3 | Fix the grader, not the agent |

The last row matters: some "failures" are eval bugs. Fixing them is part of the job.

### What to change

Match the lever to the failure category, and prefer the cheapest change that addresses it:

| Lever | Examples | Notes |
|---|---|---|
| **Prompt** | Clarify instructions, add a worked example, state the output format | Cheapest; also the easiest to overfit |
| **Tools** | Better names, descriptions, schemas, actionable error messages (see [Writing Tools the Model Can Use Well](./tool-design)) | Often fixes "wrong tool" and "bad argument" failures for good |
| **Workflow** | Split into steps, add a verifier, route by type (see [Workflow Patterns](./workflow-patterns)) | Bigger change; re-run everything |
| **Context** | Retrieve the right docs, trim noise (see [Context Engineering](./context-engineering)) | Fixes "didn't know" failures |
| **Model** | Bigger model for hard steps, smaller for easy ones | Measure cost and latency too |

Change **one** thing at a time where possible, so you know what helped. Because results are noisy, re-run with enough trials to tell a real improvement from luck: going from 7/10 to 8/10 on one case is well within noise.

### Don't overfit to the eval

If you tune prompts while staring at the same 30 cases, you will eventually "solve" those 30 — sometimes with instructions that only make sense for them. That is overfitting, the same problem as training on the test set.

- **Split the eval set.** Keep a **dev** split you read and iterate on, and a **held-out** split you only score, ideally only at milestones. If dev improves and held-out doesn't, you're overfitting.
- **Refresh the held-out split** with new real cases over time; once you've debugged a case, it is effectively dev data.
- **Watch for case-specific instructions** in prompts ("if the user asks about the purple widget…").
- **Prefer general fixes** (better tool errors) over specific ones (a new rule per failure).

### Capability evals vs regression evals

Anthropic's guide distinguishes two kinds:

| | Capability eval | Regression eval |
|---|---|---|
| **Question** | What can't it do well yet? | Does it still do what it used to? |
| **Expected score** | Low at first; that's the point | Near 100% |
| **When a case moves** | From failing to passing → it can "graduate" into the regression suite | From passing to failing → something broke |

### Regression gating in CI

Run the eval on every change that could affect behavior (prompts, tools, model version, dependencies) and block the merge if it regresses.

- **Gate on a threshold** (e.g. overall pass@1 ≥ 0.85) and on **regression cases passing every trial** (pass^k = 1).
- **Compare against the baseline**, not just a fixed number — a drop from 0.93 to 0.86 should be visible even if 0.86 clears the bar. Allow for noise, though: a tolerance band or more trials beats flaky gates.
- **Keep it fast and cheap**: a smaller "smoke" set on every PR, the full set nightly or before release.
- **Store results** (scores, costs, traces) per run so you can diff them.
- **Pin what you can**: model version, judge model and prompt, tool data. A gate that fails because a dependency changed is still useful — it told you something changed.

## Code example

In the project [`08-agent-evals`](/projects/08-agent-evals) the gate is just an exit code, which is all a CI system needs. A simplified version (the real one words its messages differently):

```python
def check_gate(report, threshold, metric="pass@1"):
    o = report["overall"]
    problems = []
    if o[metric] < threshold:
        problems.append(f"{metric} = {o[metric]:.3f} < {threshold}")
    k = o["k"]
    flaky = [c["id"] for c in report["cases"]
             if "regression" in c["tags"] and c[f"pass^{k}"] < 1.0]
    if flaky:
        problems.append(f"regression cases not reliable: {flaky}")
    return (not problems), "; ".join(problems) or "ok"

# main.py: sys.exit(0 if ok else 1)
```

A CI job then runs it like any test:

```yaml
# .github/workflows/evals.yml (sketch)
- run: uv run python main.py --trials 5 --threshold 0.85
  working-directory: projects/08-agent-evals
```

## Common misconceptions

::: warning "We need hundreds of cases before evals are useful"
A few dozen cases from real failures already catch large regressions. Start small and grow the set from what breaks.
:::

::: warning "The score is the goal"
The score is a proxy. If you push it up by special-casing eval inputs, the product doesn't improve. Track a held-out split and read transcripts.
:::

::: warning "If a case fails, the agent is wrong"
Sometimes the case is ambiguous or the grader is too strict. Fix eval bugs as seriously as agent bugs — otherwise you'll "fix" the agent toward a wrong target.
:::

::: warning "A passing gate means it's safe to ship"
The gate only covers what's in the eval set. Production still needs monitoring and online evals (see [Tracing, Cost, and Latency](./observability)).
:::

## Discussion questions

- How would you decide when a capability case should graduate into the regression suite?
- Your dev score went from 0.78 to 0.90 but held-out stayed at 0.80. What do you look at first?
- What's the cheapest eval you could add to CI today for an agent you work on?
- How many trials would you need to tell 0.85 from 0.90 with reasonable confidence? What does that imply for CI cost?

## References

- Anthropic, [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- Hamel Husain, [Your AI Product Needs Evals](https://hamel.dev/blog/posts/evals/), 2024
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
