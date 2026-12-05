# Agent Self-Evolution

> **TL;DR**: An agent can get better over time without anyone touching the model weights. It can save working procedures as reusable **skills**, remember **past episodes**, **reflect** on failures and write down lessons, and have its prompts **optimized automatically** against a metric. All of these change what goes into the context, not the model. That makes them cheap and easy to undo, but also easy to break. Every self-modification needs an eval gate, or "learning" turns into drift.

## Background and motivation

A fresh agent session forgets everything the last one learned. It rediscovers the same workaround, makes the same mistake, and asks the same clarifying question. Fine-tuning can fix that (see [Agent Training](./agent-training)), but it is slow, expensive, and needs data and infrastructure most teams don't have.

The cheaper route is to treat the agent's **non-weight state** as something that improves:

| What changes | Example | Persisted as |
|---|---|---|
| Skills / procedures | "How to deploy this repo" | Code or instruction files |
| Episodic memory | "Last time, the staging DB was read-only" | Retrievable records |
| Reflections / insights | "Always run the linter before committing" | Short natural-language rules |
| Prompts and demonstrations | A rewritten system prompt, better few-shot examples | Versioned prompt files |

Because the improvement lives in plain files and records, a human can read it, diff it, and roll it back. That's the main advantage over changing weights.

## Core concepts

### The self-improvement loop

```mermaid
flowchart LR
    T[Run task] --> F[Feedback]
    F --> R[Reflect]
    R --> U["Propose update"]
    U --> E{Eval gate}
    E -->|better| S[Commit to store]
    E -->|worse| X[Discard]
    S --> T
```

The **eval gate** is what separates self-improvement from self-corruption. Without it, the agent writes down whatever it believes after each run, and those beliefs pile up.

### Skill libraries (Voyager)

[Voyager](https://arxiv.org/abs/2305.16291) (Wang et al., 2023) is a Minecraft agent built from three parts:

1. An **automatic curriculum** that proposes new goals to explore.
2. A **skill library** of executable code. When a program accomplishes something, it is stored and can be retrieved and composed for later tasks.
3. **Iterative prompting** that refines programs using environment feedback, execution errors, and self-verification.

The key idea: once a skill is **verified**, it is stored as executable code, so it is not re-derived each time. Skills compose, so the agent's capabilities grow over time without new training.

The same pattern appears in today's harnesses as **skills**: folders of instructions and scripts that an agent loads on demand (see [Skills](./skills)). Anthropic's Agent Skills post says it hopes to let agents "create, edit, and evaluate Skills on their own". In other words, skills authored by the agent are a stated direction, not a solved problem.

### Episodic memory

Storing past episodes (task, actions, outcome) and retrieving similar ones lets an agent reuse what worked. [ExpeL](https://arxiv.org/abs/2308.10144) (Zhao et al., 2023) collects experiences on training tasks, distills them into natural-language **insights**, and recalls both insights and successful trajectories at inference time, without updating weights.

Design questions are the same as for any memory system (see [Agentic RAG and memory](./agentic-rag-memory) and [Context, state, and memory](./context-state-memory)): what to store, how to retrieve it, and when to forget.

### Reflection (Reflexion)

[Reflexion](https://arxiv.org/abs/2303.11366) (Shinn et al., 2023) reinforces an agent "through linguistic feedback" instead of gradient updates. After a failed attempt, the agent writes a verbal reflection on what went wrong and stores it in an episodic memory buffer. The next attempt reads those reflections. The paper reports large gains on coding (HumanEval), decision-making, and reasoning tasks.

Reflexion works best when there is a **reliable external signal**, such as unit tests, an environment reward, or an exact-match answer. With only the model's self-assessment, reflection can reinforce wrong beliefs. This is also the evaluator-optimizer idea from [Planning, reflection, and loops](./planning-reflection-loops), extended across attempts.

### Automatic prompt optimization (DSPy, GEPA)

Instead of hand-tuning prompts, you can **search** for better ones against a metric:

- [DSPy](https://arxiv.org/abs/2310.03714) (Khattab et al., 2023) expresses an LM pipeline as declarative modules and uses a compiler (optimizer) that tunes prompts and demonstrations to maximize a metric you give it.
- [GEPA](https://arxiv.org/abs/2507.19457) (Agrawal et al., 2025) has the model reflect in natural language on execution traces and propose prompt edits, keeping a Pareto frontier of candidates. The authors report it beating GRPO-based RL on their tasks while using far fewer rollouts.

Both need the same three ingredients: a **training set** of examples, a **metric**, and a **held-out set** to check that gains generalize.

### Comparing the approaches

| Approach | What it learns | Feedback needed | Main risk |
|---|---|---|---|
| Skill library | Reusable procedures / code | Verifiable success | Library bloat, stale or wrong skills |
| Episodic memory | Specific past cases | Outcome per episode | Retrieving irrelevant or misleading cases |
| Reflection | Lessons in words | Ideally an external signal | Self-confirmed false beliefs |
| Prompt optimization | Better instructions and examples | Metric + dataset | Overfitting to the eval set |
| Fine-tuning (for contrast) | Weights | Lots of data or rewards | Cost, regressions you can't diff |

### Guarding against drift and regressions

Self-modifying state is a production change made by a non-human author. Treat it like one:

- **Version everything**: skills, memories, and prompts live in files or tables with history, so you can diff and roll back.
- **Gate with evals**: a proposed change must beat (or at least match) the current version on a regression suite before it is committed (see [Eval-driven development](./eval-driven-development)).
- **Hold out data**: optimize on one set, accept on another.
- **Provenance**: record which run produced each memory or skill. When something breaks, you can find and purge what that run wrote.
- **Human review for high-impact changes**: new skills that run code or touch permissions should get human approval.
- **Watch for poisoning**: anything learned from untrusted input (web pages, user content) can carry injected instructions into future runs (see [Security](./security)).
- **Prune**: expire memories, merge duplicates, and remove skills that are never used or that keep failing.

## Code example

A minimal "reflect, then gate" update for a lessons file. `run_task`, `reflect`, and `evaluate` are placeholders.

```python
def maybe_learn(task, lessons, run_task, reflect, evaluate, eval_set):
    result = run_task(task, lessons)
    if result.success:
        return lessons                                   # nothing to learn

    # Ask the model for one short, general lesson from this failure
    new_lesson = reflect(task, result.trace)
    candidate = lessons + [new_lesson]

    # Gate: the new lesson set must not regress on held-out cases
    baseline = evaluate(lessons, eval_set)
    score = evaluate(candidate, eval_set)
    if score >= baseline:
        return candidate                                 # commit (version it in practice)
    return lessons                                       # discard
```

## Common misconceptions

::: warning "Self-improving means the model is learning"
In these methods the weights never change. What improves is the context the model receives: skills, memories, and prompts. Swap the model and some of that state may stop working.
:::

::: warning "More memory is always better"
Unfiltered memories add noise and cost, and they can mislead. A wrong lesson recalled on every run is worse than none. Curate, deduplicate, and expire.
:::

::: warning "Reflection fixes errors by itself"
Without an external signal, a model can reflect its way into a confident wrong answer. Reflection amplifies whatever feedback you give it, good or bad.
:::

## Discussion questions

- What evidence should an agent need before it saves a new skill: one success, several, or a passing test?
- How would you detect that a stored memory has become stale (for example, an API changed)?
- If an automatic prompt optimizer improves your eval score by 10%, how would you check that it didn't just overfit to the eval set?
- Which self-modifications should always require human approval?

## References

- Wang et al., [Voyager: An Open-Ended Embodied Agent with Large Language Models](https://arxiv.org/abs/2305.16291) (2023)
- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366) (2023)
- Zhao et al., [ExpeL: LLM Agents Are Experiential Learners](https://arxiv.org/abs/2308.10144) (2023)
- Khattab et al., [DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines](https://arxiv.org/abs/2310.03714) (2023)
- Agrawal et al., [GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning](https://arxiv.org/abs/2507.19457) (2025)
- Anthropic, [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills) (2025)
