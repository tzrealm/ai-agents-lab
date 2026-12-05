# Workflow Patterns: Chaining, Routing, Parallelization

> **TL;DR**: Three predefined-path patterns cover most LLM pipelines. **Prompt chaining** splits a task into fixed steps, with code **gates** between them. **Routing** classifies the input and sends it to a specialized handler. **Parallelization** either runs independent pieces at once (**sectioning**) or runs the same task several times and aggregates (**voting**). All three keep control flow in your code, which makes them cheaper and more predictable than agents.

## Background and motivation

[Workflows vs agents](./workflow-vs-agent) drew the line: in a workflow your code decides the steps. But "a workflow" is not one thing. Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) names five recurring patterns; the first three — chaining, routing, and parallelization — have a **fixed shape known in advance**. (The other two, orchestrator-workers and evaluator-optimizer, are covered in [the next article](./orchestrator-evaluator).)

They all build on the **augmented LLM**: in that post's words, *"an LLM enhanced with augmentations such as retrieval, tools, and memory."* Each box in the diagrams below is one such call.

Knowing these patterns by name helps in two ways. You'll recognize them inside frameworks (a [LangGraph](./langgraph) graph with conditional edges is usually routing), and you'll reach for the simplest one that works before building an agent.

## Core concepts

### Prompt chaining

> *"Prompt chaining decomposes a task into a sequence of steps, where each LLM call processes the output of the previous one."*

Between steps you can add **gates**: programmatic checks that stop or redirect the chain if an intermediate result is off track.

```mermaid
flowchart LR
    In[Input] --> C1[LLM: outline]
    C1 --> G{Gate:<br/>meets criteria?}
    G -->|pass| C2[LLM: write draft]
    G -->|fail| X[Stop or retry]
    C2 --> C3[LLM: translate]
    C3 --> Out[Output]
```

- **When to use**: the task decomposes cleanly into fixed subtasks. The post frames the trade-off as giving up latency for accuracy, by making each LLM call an easier task.
- **Examples from the post**: write marketing copy, then translate it; write a document outline, check it against criteria, then write the document.
- **Gates** are ordinary code: a JSON schema check, a length limit, "does the outline have exactly 5 sections?", a regex for required fields, a unit test.

### Routing

> *"Routing classifies an input and directs it to a specialized followup task."*

```mermaid
flowchart LR
    In[Input] --> R{Router}
    R -->|refund| H1[Refund flow]
    R -->|technical| H2[Tech support]
    R -->|general| H3[General FAQ]
    H1 --> Out[Output]
    H2 --> Out
    H3 --> Out
```

- **When to use**: inputs fall into distinct categories that are better handled separately, and the classification itself can be done accurately — by an LLM or by a traditional classifier.
- **Examples from the post**: sending customer service queries (general questions, refund requests, technical support) to different downstream processes; sending easy questions to a smaller, cheaper model and hard ones to a more capable model.
- **Why it helps**: each handler gets a focused prompt. Optimizing one prompt for all categories tends to make it worse at some of them.

### Parallelization

> *"LLMs can sometimes work simultaneously on a task and have their outputs aggregated programmatically."*

Two variants:

| Variant | What runs in parallel | Aggregation | Examples from the post |
|---|---|---|---|
| **Sectioning** | *Different* independent subtasks | Combine the pieces | One call answers the user while another screens for inappropriate content; each call evaluates a different aspect of model output |
| **Voting** | The *same* task several times | Vote, threshold, or pick the best | Several prompts review code for vulnerabilities; multiple prompts judge whether content is inappropriate, with a vote threshold to balance false positives and negatives |

```mermaid
flowchart LR
    In[Input] --> P1[LLM: aspect A]
    In --> P2[LLM: aspect B]
    In --> P3[LLM: aspect C]
    P1 --> Agg[Aggregate<br/>in code]
    P2 --> Agg
    P3 --> Agg
    Agg --> Out[Output]
```

- **When to use**: subtasks can be parallelized for speed, or you need multiple perspectives or attempts for higher confidence.
- **Sectioning** is the workflow cousin of multi-agent research — except the split is fixed by you, not chosen by a model.
- **Voting** buys reliability with tokens. It works best when outputs can be compared mechanically (a label, a yes/no, a score).

### Choosing between them

| Question | Pattern |
|---|---|
| Must step B use step A's output? | Chaining |
| Do different inputs need different handling? | Routing |
| Are the pieces independent of each other? | Sectioning |
| Is a single answer too unreliable? | Voting |
| Can't you list the subtasks in advance? | Not a fixed workflow → [orchestrator-workers](./orchestrator-evaluator) |

Patterns compose. A typical support pipeline **routes** first, then runs a **chain** inside each branch, with a **sectioned** safety check in parallel to the main answer.

## Code example

All three patterns are a few lines of plain Python around an `llm(prompt) -> str` function. No framework required.

```python
from concurrent.futures import ThreadPoolExecutor

def chain_with_gate(llm, topic: str) -> str:
    outline = llm(f"Write a 5-point outline about {topic}. One point per line.")
    points = [p for p in outline.splitlines() if p.strip()]
    if len(points) != 5:                      # gate: plain code, not another LLM
        raise ValueError(f"Outline has {len(points)} points, expected 5")
    return llm(f"Write a short article from this outline:\n{outline}")

HANDLERS = {
    "refund": "You handle refunds. Ask for the order id.",
    "technical": "You are a support engineer. Ask for logs.",
    "general": "You answer general product questions.",
}

def route(llm, ticket: str) -> str:
    label = llm(f"Classify as one of {list(HANDLERS)}. Reply with the label only.\n{ticket}")
    system = HANDLERS.get(label.strip().lower(), HANDLERS["general"])  # safe fallback
    return llm(f"{system}\n\nTicket: {ticket}")

def vote(llm, code: str, n: int = 3) -> bool:
    prompt = f"Does this code contain a security vulnerability? Answer YES or NO.\n{code}"
    with ThreadPoolExecutor(max_workers=n) as pool:
        answers = list(pool.map(lambda _: llm(prompt), range(n)))
    yes = sum(a.strip().upper().startswith("YES") for a in answers)
    return yes >= 2                            # threshold chosen for your error costs
```

Voting only adds information if the runs can differ — through different prompts (as in the post's examples) or the model's own sampling variability. Identical prompts on a deterministic setup give identical votes.

## Common misconceptions

::: warning "Chaining is just one long prompt split up"
The value is in the **gates** and in each step being simpler. A chain with no checks between steps just propagates early mistakes to the end.
:::

::: warning "The router can be sloppy; the handlers will cope"
A misrouted input gets a confidently wrong answer from a specialist. Measure routing accuracy separately and always have a fallback route.
:::

::: warning "Voting always improves accuracy"
If the runs share the same blind spot, they'll agree on the same wrong answer. Voting helps against random errors, not systematic ones.
:::

::: warning "Parallel means multi-agent"
Sectioning with fixed subtasks is a workflow. It becomes orchestrator-workers only when a model decides the split at runtime.
:::

## Discussion questions

- Pick a chain you've built or seen. Which step would benefit most from a gate, and what would the gate check?
- How would you evaluate a router separately from the handlers behind it?
- When is it worth paying 3× tokens for voting? What's the cost of a wrong answer in your domain?
- Sketch a pipeline that uses all three patterns. Where would you put the gates?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) (December 2024)
- Anthropic, [Claude Cookbooks: agent patterns](https://github.com/anthropics/claude-cookbooks/tree/main/patterns/agents) — reference notebooks for these workflows
