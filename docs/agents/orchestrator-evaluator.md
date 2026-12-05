# Orchestrator-Workers and Evaluator-Optimizer

> **TL;DR**: **Orchestrator-workers** lets a central LLM decide the subtasks *for this specific input*, delegate them to workers, and synthesize the results — use it when you can't list the subtasks in advance. **Evaluator-optimizer** pairs a generator with a critic in a loop — use it when you have clear evaluation criteria and revisions measurably help. Both need explicit budgets: how many workers, how many rounds, and when to stop.

## Background and motivation

The patterns in [Workflow patterns](./workflow-patterns) have a fixed shape. Sectioning, for example, runs subtasks you wrote down in code. But many real tasks don't decompose the same way twice: "research this market", "fix this bug across the codebase", "summarize what changed in these five reports". The right subtasks depend on the input.

Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) describes two patterns for this zone between fixed workflows and fully autonomous agents:

- **Orchestrator-workers**: *"a central LLM dynamically breaks down tasks, delegates them to worker LLMs, and synthesizes their results."*
- **Evaluator-optimizer**: *"one LLM call generates a response while another provides evaluation and feedback in a loop."*

They combine naturally: the orchestrator produces a draft from many workers, and an evaluator loop polishes it. That combination is this stage's project, [`06-research-assistant`](/projects/06-research-assistant).

## Core concepts

### Orchestrator-workers

```mermaid
flowchart TD
    Q[Input] --> O[Orchestrator:<br/>plan subtasks]
    O --> W1[Worker 1]
    O --> W2[Worker 2]
    O --> W3[Worker N]
    W1 --> S[Synthesize]
    W2 --> S
    W3 --> S
    S --> A[Answer]
```

The key difference from sectioning, per the post: subtasks *aren't pre-defined* — the orchestrator determines them based on the specific input. The post's examples: coding products that make complex changes to multiple files each time, and search tasks that gather and analyze information from multiple sources.

The pattern has three parts you must design:

**1. Dynamic decomposition.** The orchestrator returns a structured plan (e.g. JSON: `id`, `title`, `objective`, `query`). Validate it in code: cap the number of subtasks, fill defaults, reject empty plans. Anthropic's research system post found that agents struggled to judge appropriate effort, so they embedded scaling rules in the prompt — roughly one agent with 3–10 tool calls for simple fact-finding, 2–4 subagents for direct comparisons, and more than 10 for complex research.

**2. Worker prompts.** A worker knows only what you tell it. The same post lists what each subagent needs: **an objective, an output format, guidance on tools and sources, and clear task boundaries**. Short, vague instructions led to duplicated work and gaps.

```text
<subtask id="s2" title="Costs and risks">
<objective>Find the costs and failure modes.</objective>
<suggested_query>token cost coordination conflict</suggested_query>
<output_format>3-6 bullet points, each ending with [doc-id].</output_format>
<boundaries>Use at most 3 searches. Other workers cover other angles.</boundaries>
</subtask>
```

**3. Merging results.** Workers return **condensed** results, not raw tool output. The synthesizer then:

| Merge concern | What to do |
|---|---|
| Failed workers | Keep going with the rest; note the gap |
| Duplicates | Deduplicate by source or claim |
| Contradictions | Surface them, don't average them away |
| Provenance | Keep citations attached to each claim |
| Order | Return results in plan order, not completion order, for reproducibility |

### Evaluator-optimizer

```mermaid
flowchart LR
    G[Generator:<br/>draft] --> E{Evaluator:<br/>meets criteria?}
    E -->|issues| R[Revise with<br/>feedback]
    R --> E
    E -->|approved| Out[Output]
    E -->|round cap| Out
```

The post says this works well when there are **clear evaluation criteria** and **iterative refinement provides measurable value** — a signal is whether a human's feedback would demonstrably improve the output, and whether the LLM can give similar feedback. Its examples: literary translation, where the evaluator catches nuances the translator missed; and complex search, where the evaluator decides whether more searching is needed.

Design choices:

- **Explicit criteria.** "Is it good?" gives vague verdicts. "Has a Recommendation section; every bullet ends with a citation; only cites known sources" gives checkable ones.
- **Structured verdict.** Ask for JSON like `{"approved": bool, "issues": [...]}` and parse it in code. Treat unparseable output as "not approved".
- **Separate context.** The critic shouldn't inherit the generator's reasoning. A fresh reviewer judges the output, not the story behind it.
- **Mix in deterministic checks.** Anything code can check (schema, length, links resolve, tests pass) should be checked by code before or instead of an LLM.

### Stopping criteria

Every loop needs to stop. Use several conditions at once:

| Criterion | Why |
|---|---|
| Evaluator approves | The normal exit |
| Round cap (e.g. 3) | A strict critic and a stubborn generator can loop forever |
| No progress (revision ≈ previous draft) | Further rounds just burn tokens |
| Token or time budget | Hard ceiling for cost and latency |

When the loop stops without approval, **say so** downstream. In the project, the human reviewer is told "evaluator NOT satisfied" along with the open issues — see [Human-in-the-loop](./human-in-the-loop).

## Code example

These snippets are embedded from the stage project. The orchestrator's main flow — plan, dispatch, merge, refine, approve:

<<< @/../projects/06-research-assistant/orchestrator.py#research

Parallel dispatch with a thread pool. A crashed worker becomes a failed result instead of sinking the whole run, and results come back in plan order:

<<< @/../projects/06-research-assistant/orchestrator.py#dispatch

The evaluator-optimizer loop with three stopping criteria:

<<< @/../projects/06-research-assistant/evaluator.py#refine

Run `uv run python main.py --yes --strict` in the project to watch the round cap stop a loop whose evaluator never approves.

## Common misconceptions

::: warning "Orchestrator-workers is just parallelization with extra steps"
The difference is who decides the split. If your code lists the subtasks, it's sectioning. If a model decides per input, it's orchestrator-workers — with all the validation that implies.
:::

::: warning "The orchestrator should forward its whole context to workers"
That defeats context isolation and multiplies tokens. Give workers a complete but *focused* task description instead.
:::

::: warning "The model can grade its own work in the same conversation"
Self-critique in the same context can anchor on the reasoning that produced the draft. A separate evaluator call with explicit criteria is more reliable.
:::

::: warning "More rounds always mean a better result"
Returns diminish quickly, and a critic with vague criteria can push the draft in circles. Cap the rounds and track whether scores actually improve.
:::

## Discussion questions

- What would you validate in an orchestrator's plan before dispatching any worker?
- Your evaluator approves 100% of first drafts. Is that good news? How would you check?
- Which of your evaluation criteria could be checked by code instead of an LLM?
- When the round cap is hit, should the system return the last draft, the best-scoring draft, or nothing?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Madaan et al., [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/abs/2303.17651) (2023)
- Hands-on: [`06-research-assistant`](/projects/06-research-assistant)
