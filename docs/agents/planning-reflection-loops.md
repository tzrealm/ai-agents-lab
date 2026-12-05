# Planning, Reflection, and Loop Engineering

> **TL;DR**: Three habits keep an agent on track over many steps. **Planning** makes the task list explicit, often as a todo tool the agent updates. **Reflection** has the agent critique its own attempts and carry lessons forward. **Loop engineering** wires the agent to *objective* feedback (tests, linters, validators) and lets it iterate until the checks pass. Self-critique without external feedback is unreliable; feedback from the environment is what makes iteration converge.

## Background and motivation

A bare ReAct loop ([The Agent Loop and ReAct](./agent-loop-react)) decides one step at a time. That works for short tasks. On longer ones, agents lose the thread. They forget a subtask, declare victory early, or fix one bug and introduce two. Two causes stand out. The overall plan exists only implicitly in a growing history, and the agent has no reliable signal for whether its output is actually right.

This article covers the techniques that address both: explicit plans, reflection, and feedback loops. It ends with error recovery, which is where all three meet.

## Core concepts

### Explicit plans: the todo tool

The simplest planning mechanism is a tool the agent uses to write and update its own task list:

```json
{"todos": [
  {"content": "Read the notes", "status": "completed"},
  {"content": "Compute the total", "status": "in_progress"},
  {"content": "Write summary.txt", "status": "pending"}
]}
```

Coding harnesses such as Claude Code ship a tool like this. Why does such a simple tool help?

- **It externalizes the plan.** The list lives in harness state, survives [compaction](./context-compaction), and can be shown to the user.
- **It re-anchors attention.** Every update puts the remaining work back near the end of the context, where models attend well ([Context Engineering](./context-engineering)).
- **It makes progress checkable.** "All items completed" is a stop condition you can verify. You can also notice when an agent tries to finish with items still pending.

Useful rules to enforce in the tool: send the full list each time (idempotent), at most one item `in_progress`, and reject invalid statuses with a clear error. The project's `TodoList` does exactly this.

### Plan-then-execute vs interleaved planning

```mermaid
flowchart LR
    subgraph PE[Plan then execute]
        P1[Plan all steps] --> E1[Execute 1] --> E2[Execute 2] --> E3[Execute 3]
    end
    subgraph IL[Interleaved]
        T1[Plan] --> A1[Act] --> O1[Observe] --> R1[Revise plan] --> A2[Act]
    end
```

| | Plan-then-execute | Interleaved (ReAct + todo) |
|---|---|---|
| How | Produce a full plan, then run each step (often with a cheaper model or fixed code) | Plan roughly, act, and revise the plan as observations arrive |
| Strengths | Predictable, reviewable, cheap to execute, easy to approve up front | Adapts to surprises; handles unknown environments |
| Weaknesses | Brittle when step 2 reveals the plan was wrong | Can wander; harder to predict cost |
| Good for | Well-understood tasks, approval workflows | Debugging, research, exploration |

Research prompting work supports planning first even for single-call reasoning. Plan-and-Solve prompting ([Wang et al., 2023, arXiv:2305.04091](https://arxiv.org/abs/2305.04091)) asks the model to first devise a plan, then carry it out, and reports fewer missing-step errors than zero-shot chain-of-thought. In agents, the common practical middle ground is to plan up front and *replan* whenever an observation contradicts the plan.

### Reflection and self-critique

Reflection means the agent looks back at an attempt, says what went wrong, and uses that next time.

- **Self-Refine** ([Madaan et al., 2023, arXiv:2303.17651](https://arxiv.org/abs/2303.17651)): one model drafts, critiques its own draft, and revises, over several rounds, with no extra training.
- **Reflexion** ([Shinn et al., 2023, arXiv:2303.11366](https://arxiv.org/abs/2303.11366)): after a failed trial, the agent writes a verbal reflection on the feedback it received and stores it in an episodic memory buffer. That memory shapes the next trial. The authors describe it as reinforcing agents "not by updating weights, but instead through linguistic feedback." The paper reports 91% pass@1 on HumanEval, against 80% for the GPT-4 baseline it cites.

There is an important caveat. [Huang et al., 2023, arXiv:2310.01798](https://arxiv.org/abs/2310.01798), "Large Language Models Cannot Self-Correct Reasoning Yet", found that **without external feedback**, models struggle to fix their own reasoning, and performance sometimes gets worse after self-correction. Reflexion's coding results rely on feedback from executing tests. The lesson is that reflection works best when it reflects *on evidence*.

### Loop engineering: iterate against objective feedback

Loop engineering is the practical form of that lesson. Give the agent a check it can't argue with, and let it iterate until the check passes.

```mermaid
flowchart LR
    W[Write / change] --> C["Check<br/>tests, lint, schema"]
    C -->|pass| D[Done]
    C -->|fail| F[Read errors]
    F --> W
    C -->|budget hit| S[Stop + report]
```

| Feedback source | What it verifies | Example |
|---|---|---|
| Unit / integration tests | Behavior | `pytest` exit code and failure output |
| Type checkers, linters | Static correctness, style | `mypy`, `ruff` |
| Schema validators | Output shape | JSON Schema, Pydantic |
| Compilers, interpreters | It runs at all | Build errors, tracebacks |
| Domain checks | Business rules | "Totals add up", "all citations resolve" |
| An evaluator model | Fuzzy quality | Rubric grading ([Orchestrator-Workers and Evaluator-Optimizer](./orchestrator-evaluator)) |

Design guidelines:

- **Make the feedback precise and short.** Return the failing test names and the relevant traceback lines, not 5,000 lines of log.
- **Make "done" depend on the check, not on the model's opinion.** The harness, not the model, decides that the tests passed.
- **Bound the iterations.** Keep a retry budget per check, plus the global step, time, and cost budgets.
- **Watch for gaming.** An agent under pressure to pass tests may edit the tests. Protect checks the agent shouldn't modify, and review diffs.

This is why [coding agents work well](./what-is-an-agent): the environment gives fast, objective feedback. Loop engineering means bringing that property to other domains wherever you can.

### Error recovery

Errors are feedback too. A robust loop treats them in layers:

| Error | Where to handle | How |
|---|---|---|
| Bad tool arguments, missing file | Tool → model | Return `is_error` with an actionable message ("no such file; use list_files") |
| Transient failure (timeout, rate limit) | Harness | Retry with backoff, invisible to the model ([Fault Tolerance](./fault-tolerance)) |
| Repeated identical failure | Harness → model | Loop detection: tell the model it's repeating itself, then stop |
| Wrong approach | Model | Reflection plus plan revision: mark the item blocked, try an alternative |
| Unrecoverable | Harness → user | Stop with a clear status and partial results; ask a human ([Human-in-the-Loop](./human-in-the-loop)) |

## Code example

A minimal check-and-retry loop around an agent. The agent does the work; the harness decides whether it passed.

```python
def solve_with_checks(agent, task, check, max_rounds=4):
    feedback = ""
    for round_no in range(1, max_rounds + 1):
        prompt = task if not feedback else (
            f"{task}\n\nYour previous attempt failed these checks:\n{feedback}\n"
            "Reflect briefly on why, update your plan, then fix it.")
        result = agent.run(prompt)
        ok, report = check()                 # objective: run tests / validators
        if ok:
            return {"status": "passed", "rounds": round_no, "answer": result.answer}
        feedback = report[-2000:]            # short, precise feedback
    return {"status": "failed_checks", "rounds": max_rounds, "last_report": feedback}
```

The project implements the todo tool (`tools.py`), feeds tool errors back as `is_error` results, and detects repeated calls (`agent.py`). See [`03-react-agent`](/projects/03-react-agent).

## Common misconceptions

::: warning "Asking the model to double-check its answer makes it correct"
Without new information, self-critique often just rephrases the same answer, and sometimes talks the model out of a correct one. Give it evidence to reflect on: test output, validator errors, retrieved sources.
:::

::: warning "A detailed upfront plan is always better"
Plans are hypotheses. In unfamiliar environments, the first observation often invalidates step 3. Plan enough to stay oriented, and replan when the facts change.
:::

::: warning "If the tests pass, the task is done"
Tests check what they check. Agents can overfit to weak tests or modify them. Pair automated checks with protected test files, diff review, and evals on held-out cases.
:::

## Discussion questions

- What objective checks could you give a research agent or a writing agent, where there are no unit tests?
- When would you choose plan-then-execute over interleaved planning for a production workflow?
- How would you stop an agent from "passing" by deleting the failing test?
- Reflexion stores lessons across trials. What should such a memory contain, and when should entries expire?

## References

- Shinn et al., [Reflexion: Language Agents with Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366), 2023
- Madaan et al., [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/abs/2303.17651), 2023
- Huang et al., [Large Language Models Cannot Self-Correct Reasoning Yet](https://arxiv.org/abs/2310.01798), 2023
- Wang et al., [Plan-and-Solve Prompting](https://arxiv.org/abs/2305.04091), 2023
- Yao et al., [ReAct](https://arxiv.org/abs/2210.03629), 2022
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) — see "evaluator-optimizer"
