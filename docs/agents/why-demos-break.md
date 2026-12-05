# Why Agent Demos Break in Production

> **TL;DR**: Demos run the happy path a few times. Production runs every path thousands of times. Small per-step error rates compound over many steps, and agents add failure modes plain LLM apps don't have: loops, context drift, bad tool calls, runaway cost, and prompt injection. Each has a known mitigation — and most of this roadmap is about them.

## Background and motivation

Getting an agent to work once is easy. Getting it to work reliably is the actual job. Knowing the failure modes early tells you what to build in from the start and why later stages (context engineering, evals, harness design, security) exist.

## Core concepts

### Errors compound

If each step succeeds with probability $p$ and a task needs $n$ steps, then — assuming independent steps and no recovery — the whole task succeeds with probability:

$$
P(\text{success}) = p^{\,n}
$$

| Per-step success $p$ | 5 steps | 10 steps | 20 steps | 50 steps |
|---|---|---|---|---|
| 99% | 95% | 90% | 82% | 61% |
| 95% | 77% | 60% | 36% | 8% |
| 90% | 59% | 35% | 12% | 0.5% |

A step that works 95% of the time feels reliable in a demo. Chain 20 of them and the task fails nearly two-thirds of the time. Real agents do better than this naive model only because they can **notice and recover** from errors — which is why verification and feedback loops matter so much.

### Common failure modes

| Failure mode | What you see | Mitigation | Stage |
|---|---|---|---|
| **No stop condition** | Loops forever, repeats the same tool call | Step, time, and cost budgets; loop detection | 3 |
| **Context drift / overflow** | Forgets the goal, contradicts earlier steps, hits the context limit | Context engineering, compaction, explicit plans | 3 |
| **Fragile tool contracts** | Wrong tool, malformed arguments, confused by vague errors | Clear names and descriptions, strict schemas, actionable error messages | 2 |
| **Hallucinated facts or arguments** | Invents IDs, file paths, or results | Require lookups before actions, validate arguments | 2, 3 |
| **Happy-path testing only** | Works in demo, fails on real inputs | Eval sets drawn from real cases, regression tests | 8 |
| **Non-deterministic environment** | Flaky results from APIs, timing, data changes | Retries, idempotent tools, timeouts | 8 |
| **Runaway cost and latency** | A single task takes minutes and costs dollars | Budgets, smaller models for sub-steps, caching | 8 |
| **Over-acting** | Takes destructive or unrequested actions | Least-privilege tools, human approval for risky actions | 6, 7 |
| **Prompt injection** | Follows instructions hidden in web pages, files, or tool results | Treat tool output as data, trust boundaries outside the model, sandboxing | 8 |
| **Ambiguous goals** | Confidently solves the wrong problem | Clarifying questions, explicit success criteria | 1, 3 |

### What a demo hides

A demo usually has: a hand-picked input, a short task, a cooperative environment, an operator who reruns until it works, and no adversary. Production removes every one of those.

### A pre-launch checklist

Before calling an agent "done", you should be able to answer yes to:

- [ ] Does it have hard limits on steps, time, and cost?
- [ ] Do tools return clear, structured errors the model can act on?
- [ ] Is every step logged so a run can be replayed?
- [ ] Is there an eval set of realistic cases with a measured success rate?
- [ ] Do risky actions require approval or run in a sandbox?
- [ ] Does it treat content from tools (web pages, files, emails) as untrusted data?
- [ ] Is there a fallback when the agent gives up?

### When not to build an agent

- The steps are known → use a workflow ([Workflows vs Agents](./workflow-vs-agent)).
- There's no reliable signal of progress or success.
- Mistakes are costly and irreversible, and you can't sandbox or gate them.
- Latency or cost budgets are tight and predictable behavior matters more than flexibility.

## Common misconceptions

::: warning "A better model will fix it"
Better models raise $p$, but compounding still applies, and many failures (no budget, vague tools, prompt injection) are harness problems that no model fixes.
:::

::: warning "If it worked in testing, it works"
A handful of manual runs is not a test. Without an eval set you don't know your success rate — only that it succeeded at least once.
:::

## Discussion questions

- Using the table, roughly how reliable would each step need to be for a 30-step task to succeed 90% of the time?
- Which failure modes can be caught automatically, and which need a human?
- Why is prompt injection harder to prevent in an agent than in a chatbot?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Zero2Agent, [为什么很多 Agent Demo 一落地就不稳定](https://onefly.top/zero2Agent/learn-agent-basic/04-why-agent-demos-break/index.html) (Chinese)
