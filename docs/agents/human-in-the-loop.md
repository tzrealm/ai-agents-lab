# Human-in-the-Loop

> **TL;DR**: Human-in-the-loop (HITL) means the agent **pauses at chosen points** so a person can approve, edit, reject, or answer a question before it continues. The building blocks are **approval gates** before risky actions, **interrupts** that save state and resume later, **checkpoints** that make pausing safe, and **escalation** rules (often driven by confidence or risk) that decide when to ask. Good HITL is rare, well-placed, and shows the reviewer exactly what they need to decide.

## Background and motivation

[Why demos break](./why-demos-break) listed the risks: compounding errors, actions that can't be undone, prompt injection. Evals and sandboxes reduce them, but some decisions shouldn't be fully automated — sending money, emailing a customer, deleting data, merging to production, publishing a report under someone's name.

Anthropic's [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) notes that agents can pause for human feedback at checkpoints or when encountering blockers, and that stopping conditions such as a maximum number of iterations help maintain control. The question is not *whether* to involve humans, but **where**, **how often**, and **with what information**.

## Core concepts

### Where a human can step in

```mermaid
flowchart LR
    P[Plan] --> H1{Approve<br/>plan?}
    H1 -->|yes| A[Act]
    H1 -->|edit| P
    A --> H2{Risky<br/>action?}
    H2 -->|yes| H3[Ask human]
    H2 -->|no| D[Continue]
    H3 -->|approve| D
    H3 -->|reject| P
    D --> H4{Final<br/>review}
    H4 --> Out[Publish]
```

| Mechanism | What happens | Typical use |
|---|---|---|
| **Approval gate** | Execution stops before an action until a person says yes or no | Shell commands, payments, sending email, publishing |
| **Edit / review** | The person changes the proposed action or content, then it continues | Tool arguments, drafts, plans |
| **Clarifying question** | The agent asks for missing information | Ambiguous requests |
| **Escalation** | The agent hands the case to a human when it's out of its depth | Low confidence, policy edge cases, repeated failures |
| **Interrupt by the user** | The person stops or redirects the agent mid-task | Agent went off track (see [Sessions and interrupts](./sessions-interrupts)) |

### Interrupts and checkpoints

A pause might last seconds or days. The agent's process may restart in between. So "wait for a human" really means:

1. **Checkpoint** the state (messages, plan, pending action) to durable storage.
2. **Surface** a request to a person — in a UI, a chat message, a ticket.
3. **Resume** from the checkpoint with the person's answer.

[LangGraph](./langgraph) is a good example of this design. Its [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) work like this:

- Calling `interrupt(value)` inside a node pauses the graph and saves state through a **checkpointer**; the value is returned to the caller under `__interrupt__`.
- A **thread id** in the config identifies which saved state to resume.
- You resume by invoking the graph again with the same thread id and `Command(resume=...)`; that value becomes the return value of `interrupt()`.
- On resume, the node **restarts from the beginning**, so code before `interrupt()` runs again. Side effects before the interrupt must be idempotent — or placed after it.

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command

class State(TypedDict):
    approved: bool

def approval(state: State):
    decision = interrupt("Approve this action?")  # pauses here
    return {"approved": decision}                 # gets the resume value

builder = StateGraph(State)
builder.add_node("approval", approval)
builder.add_edge(START, "approval")
builder.add_edge("approval", END)
graph = builder.compile(checkpointer=InMemorySaver())

config = {"configurable": {"thread_id": "1"}}
result = graph.invoke({"approved": False}, config)
print(result["__interrupt__"])                     # pending interrupt payload
final = graph.invoke(Command(resume=True), config)
print(final["approved"])                           # True
```

The docs also warn against wrapping `interrupt()` in a bare `try/except` (it works by raising an exception) and against reordering interrupt calls between runs, since resume values are matched by position.

### When to ask: risk and confidence

Asking on every step trains people to click "approve" without reading. Decide **per action** using risk, and **per case** using confidence:

| | Low risk (read, search, draft) | High risk (write, send, pay, delete) |
|---|---|---|
| **High confidence** | Proceed | Ask, or proceed within tight limits (amount caps, allowlists) |
| **Low confidence** | Proceed, flag in the final review | Always ask, or escalate |

"Confidence" must come from a signal you trust, not from the model saying "I'm 95% sure". Better signals: an evaluator's verdict against explicit criteria, whether tests passed, agreement across several samples, retrieval scores, a classifier trained on past escalations, or simple rules (new recipient, amount above threshold, first time touching this file). Calibrate thresholds against real outcomes — see [Evaluating agents](./evaluating-agents).

**Escalation** is the case-level version: after N failed attempts, on a policy edge case, or when the user asks for a human, hand over with a summary of what was tried so the person doesn't start from zero.

### UX for reviewing agent actions

A review request is only as good as what it shows:

- **The exact action**, not a paraphrase: the command, the diff, the email text, the amount and recipient.
- **Why**: the agent's short rationale and the evidence (sources, test results).
- **What's uncertain**: open issues, evaluator objections, anything the agent couldn't verify.
- **The blast radius**: reversible or not, who is affected.
- **Clear choices**: approve, edit, reject with feedback — and what happens after each.
- **Batching**: group similar low-risk approvals; never batch high-risk ones.
- **An audit log**: who approved what and when.

Claude Code and Codex CLI are worked examples of approval modes for tool calls; see [Permissions and sandboxing](./permissions-sandboxing).

## Code example

The stage project puts a single approval gate before "publishing" the report. The hook receives the draft, the sources, how many evaluator rounds ran, whether the evaluator was satisfied, and any open issues:

<<< @/../projects/06-research-assistant/approval.py#console

Tests pass `auto_approve` or `auto_deny` instead, so the whole pipeline runs offline; a rejected report keeps its draft but never sets `final`. Because the evaluator can stop at its round cap without approving, the reviewer is told explicitly when to look harder.

## Common misconceptions

::: warning "More approvals means more safety"
Approval fatigue is real. Too many prompts and people approve everything. Gate the few actions that matter and automate the rest within limits.
:::

::: warning "The model's stated confidence is a good threshold"
Self-reported confidence is often poorly calibrated. Use external signals and check thresholds against outcomes.
:::

::: warning "Pausing is just calling `input()`"
That works in a demo. In production, the process may die while waiting. You need checkpointed state and idempotent resumption.
:::

::: warning "Once a human approved, the action is safe"
Approval is only as good as the information shown. Show the exact action and the evidence, not the agent's summary of it.
:::

## Discussion questions

- List the actions your agent can take. Which ones need an approval gate, and which can be automated with limits?
- What signal would you use for "confidence" in your domain, and how would you calibrate it?
- Design the review screen for an agent that wants to send a refund. What must be on it?
- A human rejected the draft with feedback. Should the agent revise, re-plan, or stop?

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- LangGraph docs, [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- Hands-on: [`06-research-assistant`](/projects/06-research-assistant)
