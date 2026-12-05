# Agentic RAG and Memory Architectures

> **TL;DR**: Classic RAG retrieves once, before the model sees the question. **Agentic RAG** turns retrieval into a tool: the agent decides *whether* to search, *what* to search for, and *whether to search again* — which is what multi-hop questions need. **Memory** is the same idea pointed at the agent's own experience: it writes facts, events, and procedures to long-term stores and retrieves them later. The hard parts are deciding what to write, and updating or forgetting what's no longer true.

## Background and motivation

The pipeline in [RAG Fundamentals](./rag-fundamentals) always does the same thing: embed the user's message, take the top k, generate. That breaks in three common situations:

- **No retrieval needed.** "Thanks!" or "Reformat that as a table" still triggers a search, wasting tokens and sometimes pulling irrelevant text into the answer.
- **The question isn't a good query.** "Who owns the service that failed in yesterday's incident?" needs one search to find the incident, then a *second* search using what the first one returned. You can't write the second query until you've read the first result.
- **The knowledge isn't in a corpus at all.** It was in last week's conversation: the user's preferences, a decision you made together, a fix that worked.

The first two call for **agentic retrieval**; the third calls for **memory**. Both rest on the same mechanisms: tools, the [agent loop](./agent-loop-react), and a store the agent can search.

## Core concepts

### Retrieval as a tool

Instead of retrieving before the model runs, give the model a `search` tool and let it drive:

```mermaid
flowchart LR
    Q[Question] --> M[Model]
    M -->|"search(query)"| S[Retriever]
    S -->|chunks + ids| M
    M -->|needs more?| M
    M -->|done| A["Answer<br/>with citations"]
```

| | Classic RAG | Agentic RAG |
|---|---|---|
| When to retrieve | Always, once | When the model decides |
| Query | The user's raw message | Written by the model; can be rewritten |
| Number of searches | 1 | 0 to many |
| Multi-hop | No | Yes — later queries use earlier results |
| Cost and latency | Predictable | Variable; needs a step budget |
| Testing | Deterministic retrieval step | Must test the decisions too |

The tool is designed like any other ([Writing tools the model can use well](./tool-design)): a clear description of *when* to search, a `query` parameter, optional `k` and metadata filters, and results that carry citable ids. The model's other tools can be retrieval too — `grep`, `read_file`, a SQL query, a web search. Coding agents mostly do "retrieval" this way, by searching files directly rather than through a vector index.

### Multi-hop retrieval

Interleaving reasoning and retrieval is what the ReAct loop does naturally. Research systems made the pattern explicit:

- **IRCoT** ([Trivedi et al., 2022](https://arxiv.org/abs/2212.10509)) alternates retrieval with chain-of-thought steps, so each reasoning step can trigger a new retrieval and each retrieval informs the next step. It improved multi-step QA over a single retrieve-then-read pass.
- **Self-RAG** ([Asai et al., 2023](https://arxiv.org/abs/2310.11511)) trains a model to decide *when* to retrieve and to critique retrieved passages and its own output with special reflection tokens.

With today's tool-calling models you usually get this behavior from a prompted agent loop rather than a specially trained model — but the failure modes are the same: **under-retrieval** (answering from parametric memory when it should have searched), **over-retrieval** (searching for everything, burning context), and **query drift** (successive searches wandering off-topic). Cap the number of searches, and include "should not search" and "needs two hops" cases in your eval set.

### Memory types

The CoALA framework ([Sumers et al., 2023](https://arxiv.org/abs/2309.02427)) borrows categories from cognitive science that map cleanly onto agents:

| Memory | What it holds | Agent example | Typical store |
|---|---|---|---|
| **Working** | Information for the current decision | The current context window | The prompt itself |
| **Episodic** | Records of past experience | "Last Tuesday the deploy failed because of a missing env var" | Session logs, event records with timestamps |
| **Semantic** | Facts about the world and the user | "The user prefers Python; the repo uses uv" | Key-value profile, notes, vector store |
| **Procedural** | How to do things | System prompt, skills, code, tool definitions | Files, prompts, the agent's code (and the model's weights) |

In CoALA's terms, **retrieval** reads from long-term memory into working memory and **learning** writes to long-term memory. RAG over a document corpus is retrieval from semantic memory someone else wrote; agent memory adds the write path. Procedural memory is why [skills](./skills) matter: loading "how to do X" on demand is procedural retrieval. Short-term state within a session is covered in [Context, state, and memory](./context-state-memory).

### Writing to memory

Writing is a design decision, not a side effect. Two common patterns:

- **In the loop**: give the agent a `remember` (or `save_note`) tool and let it decide what's worth keeping. Simple and transparent, but competes with the main task for attention.
- **In the background**: after a session (or every N turns), a separate LLM call extracts durable facts and events from the transcript. Keeps the main loop focused; adds a pipeline to maintain.

Either way, decide **what** deserves storage (stable preferences and decisions, not every message), **in what form** (an atomic fact with a timestamp and source beats a raw transcript chunk), and **who can see it** (per user, per project, shared).

### Updating and forgetting

A memory store that only grows becomes wrong over time: the user switched to TypeScript, the API changed, the bug was fixed. Strategies:

- **Update instead of append**: before writing, search for related memories and let the model decide to add, update, or delete.
- **Timestamps and provenance**: keep when and where each memory came from, so conflicts can be resolved in favor of newer, better-sourced ones.
- **Ranking by more than similarity**: Generative Agents ([Park et al., 2023](https://arxiv.org/abs/2304.03442)) score memories by a combination of **recency** (exponential decay since last access), **importance** (rated by the model), and **relevance** (embedding similarity), and periodically synthesize higher-level **reflections** from raw memories.
- **Explicit deletion**: users should be able to see and remove what the agent remembers about them.

Memory is also an attack surface: a prompt injection that gets written to long-term memory affects every future session. Treat memories as untrusted data, like any retrieved text ([Security](./security)).

### Example: MemGPT

MemGPT ([Packer et al., 2023](https://arxiv.org/abs/2310.08560)) treats the context window like an operating system treats RAM, and moves data between tiers through function calls the model makes itself:

```mermaid
flowchart TB
    subgraph Main["Main context (prompt)"]
        SI[System instructions]
        WC[Working context]
        FQ["FIFO queue<br/>+ recursive summary"]
    end
    subgraph External["External context"]
        RS["Recall storage<br/>(all messages)"]
        AS["Archival storage<br/>(any text)"]
    end
    WC <-->|function calls| AS
    FQ -->|evict| RS
    RS -->|search| FQ
    AS -->|search| FQ
```

- **Main context** holds read-only system instructions, a fixed-size read/write **working context**, and a FIFO queue of recent messages whose first entry is a recursive summary of evicted ones.
- **External context** has **recall storage** (every message, including evicted ones) and **archival storage** (arbitrary text, searched by vector similarity, paginated).
- When the prompt nears capacity (the paper's example threshold is 70%), a system message warns the model so it can save important information; at the flush threshold, older messages are evicted and the summary is updated.
- A `request_heartbeat` flag on function calls lets the model chain several memory operations before yielding back to the user.

The core idea — the model manages its own memory through tools, under pressure from a finite window — shows up in many later agent memory systems and in [context compaction](./context-compaction).

## Code example

A retrieval tool and a memory tool, side by side:

```python
TOOLS = [
    {"name": "search_docs",
     "description": "Search the product docs. Use for questions about features or APIs. "
                    "Returns chunks with ids like [doc#3]; cite them. Search again with "
                    "different words if results are off-topic.",
     "input_schema": {"type": "object",
                      "properties": {"query": {"type": "string"}},
                      "required": ["query"]}},
    {"name": "remember",
     "description": "Save a durable fact about the user or project (a preference, a decision). "
                    "Not for transient chat. Overwrites an existing memory with the same key.",
     "input_schema": {"type": "object",
                      "properties": {"key": {"type": "string"}, "fact": {"type": "string"}},
                      "required": ["key", "fact"]}},
]

def remember(store: dict, key: str, fact: str) -> str:
    store[key] = {"fact": fact, "updated_at": now()}   # update, don't append
    return f"Saved {key!r}."
```

Hands-on: [`04-rag-pipeline`](/projects/04-rag-pipeline) has an agentic mode where the model drives a `search` tool through a manual tool-use loop, with a scripted fake model in tests covering parallel searches, bad tool input, and no-retrieval answers.

## Common misconceptions

::: warning "Agentic RAG is always better than classic RAG"
It costs more model calls, adds latency, and makes behavior less predictable. If nearly every question needs exactly one lookup, a fixed retrieve-then-generate step is simpler and easier to evaluate.
:::

::: warning "Memory means putting every message in a vector database"
Raw transcripts are noisy and full of superseded facts. Useful memory is curated: extracted facts and events with timestamps, updated when they change.
:::

::: warning "A memory, once written, is true"
Facts go stale and sources can be wrong or malicious. Keep provenance, prefer newer information, let users delete memories, and treat stored memories as untrusted input.
:::

::: warning "A huge context window removes the need for memory"
Sessions end, and even within a session cost and attention limits apply. Long-term memory is about what survives across sessions and what gets pulled back in on purpose.
:::

## Discussion questions

- Give an example question where classic RAG would fail but a two-hop agentic search would succeed. How would you test it?
- For an assistant you use, which memories would be episodic, semantic, and procedural?
- Would you rather write memories in the loop or in the background? What would make you switch?
- How should an agent handle two memories that contradict each other?

## References

- Trivedi et al., [Interleaving Retrieval with Chain-of-Thought Reasoning for Knowledge-Intensive Multi-Step Questions](https://arxiv.org/abs/2212.10509) (IRCoT), 2022
- Asai et al., [Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection](https://arxiv.org/abs/2310.11511), 2023
- Yao et al., [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629), 2022
- Sumers et al., [Cognitive Architectures for Language Agents](https://arxiv.org/abs/2309.02427) (CoALA), 2023
- Park et al., [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/abs/2304.03442), 2023
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023 — see the memory section
