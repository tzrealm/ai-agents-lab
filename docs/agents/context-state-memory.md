# Context, State, and Memory

> **TL;DR**: The model is stateless: on every call it sees only what you send in the context window. Everything an agent "remembers" is something your harness chose to put back in. Distinguish three scopes: **context** (this call), **state** (this task or session, held by your code), and **long-term memory** (across sessions, in external storage the agent reads and writes through tools).

## Background and motivation

Chat interfaces make it look as if the model remembers the conversation. It doesn't. Each API call is independent, and the "memory" is the client re-sending the whole history every time. This one fact explains a lot of agent behavior. Agents forget instructions buried 50 turns back. Costs grow with every step. A new session starts from zero unless you built something to carry knowledge over.

Before you can engineer context (next article) or compact it ([Context Compaction](./context-compaction)), you need a clear model of what lives where. This article builds that model.

## Core concepts

### What the model sees on each call

On every turn, a tool-calling agent sends roughly this:

| Part | Typical content | Changes between calls? |
|---|---|---|
| System prompt | Role, rules, how to work, output format | Rarely |
| Tool definitions | Name, description, input schema for each tool | Rarely |
| Task | The user's goal, often the first user message | No |
| History | Assistant turns (text + tool calls) and tool results | Grows every step |
| Injected state | Current plan, retrieved documents, reminders | Sometimes |

Everything else (the files on disk, the database, what happened in yesterday's session) does not exist for the model unless a tool brings it in. As [Core Components](./core-components) put it, the context window is the agent's whole working world for that turn.

### Three scopes of "memory"

```mermaid
flowchart TB
    subgraph S[Session state - your code]
        C["Context window<br/>this call"]
        H[Full history]
        P[Plan / todo list]
    end
    L[("Long-term memory<br/>files, DB, vectors")]
    H -->|select| C
    P -->|inject| C
    C -->|tool call| L
    L -->|tool result| C
```

- **Context**: what goes into *this* model call. It is bounded by the context window, and in practice by cost and attention long before that.
- **State**: what your harness keeps for the current task or session. That includes the full message history (which may be longer than what you send), the todo list, counters for budgets and loop detection, and the files the agent created. State is ordinary program data. You decide what of it becomes context.
- **Long-term memory**: what survives after the session ends. It sits in external storage and enters context only through tools or deliberate injection at session start.

The common terms map onto these scopes like this:

| Term | Scope | Example |
|---|---|---|
| Short-term / working memory | Context + session state | The message history of the current task |
| Scratchpad | Session state (sometimes context) | Notes or a plan the agent writes while working |
| Long-term memory | External storage | A `/memories` directory, a user-preferences table |
| Episodic memory | External storage | Records of past runs ("last time, the deploy failed because...") |
| Semantic memory | External storage | Facts and knowledge, often behind retrieval ([Agentic RAG and Memory](./agentic-rag-memory)) |

### Short-term memory: the message history

Within a task, the history *is* the agent's memory. It has three properties to design around:

1. **It only grows.** Each step adds an assistant turn and tool results. Large tool results (a whole file, a long search page) dominate the size.
2. **It is re-sent on every call.** Cost per step grows roughly linearly with history length, so total cost grows roughly quadratically with steps (prompt caching reduces the price, not the size).
3. **Its quality degrades.** Long, noisy contexts make models less reliable at finding what matters. This is discussed under *context rot* in [Context Engineering](./context-engineering).

The tools for managing it are trimming, clearing old tool results, and summarization. They are the subject of [Context Compaction](./context-compaction).

### Scratchpads and structured notes

A scratchpad is space for the agent's own working notes. It might hold a plan, intermediate findings, or a list of what's been tried. It can live in two places:

- **In context**, as part of the conversation (the model's own reasoning text, or a todo list echoed back by a tool).
- **Outside context**, as a file or structured object the agent updates through a tool and re-reads when needed.

The second form is more robust. When the history is compacted, a summary can lose details, but a notes file or a todo list in your harness's state survives. Anthropic's [context engineering post](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) calls this *structured note-taking*: the agent regularly writes notes that persist outside the context window and are pulled back in later. The project's `todo_write` tool is a small example. The todo list lives in program state, and the compactor pins it into every summary.

### Long-term memory via tools

To remember across sessions, the agent needs storage and tools to use it. Common shapes:

- **A file directory** the agent can view, create, and edit. Anthropic's API offers a [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool) (`memory_20250818`) that defines the commands (`view`, `create`, `str_replace`, `insert`, `delete`, `rename`). It runs *client-side*: the model requests operations under `/memories`, and your application executes them against storage you control.
- **A key-value or SQL store** for structured facts (user preferences, project settings).
- **A vector store** for fuzzy recall over many past notes or documents (stage 4).
- **Research systems** such as MemGPT ([Packer et al., 2023, arXiv:2310.08560](https://arxiv.org/abs/2310.08560)), which borrows the operating-system idea of memory tiers. The model moves information between a small "main context" and larger external storage.

Long-term memory brings problems that short-term memory doesn't have. What is worth remembering? How do stale or wrong memories get corrected? Who can read them? And memory written from untrusted input is a persistence vector for [prompt injection](./security).

## Code example

The harness owns all state. The model only sees what `build_context` returns.

```python
@dataclass
class Session:
    task: str
    history: list[dict] = field(default_factory=list)   # short-term memory (state)
    todos: TodoList = field(default_factory=TodoList)  # scratchpad (state)
    steps: int = 0                                      # bookkeeping (never sent)

def build_context(session: Session, memory_store) -> list[dict]:
    """Decide what of the state becomes context for this call."""
    prefs = memory_store.get("user_preferences")        # long-term memory, loaded once
    head = f"{session.task}\n\nKnown user preferences:\n{prefs}" if prefs else session.task
    return [{"role": "user", "content": head}] + session.history[-40:]  # crude trim
```

The project keeps state in `ShortTermMemory` (`memory.py`) and `TodoList` (`tools.py`). See [`03-react-agent`](/projects/03-react-agent).

## Common misconceptions

::: warning "The model remembers earlier turns"
It re-reads them, because you re-sent them. Drop a message from the history and it's gone. That is also what makes compaction possible.
:::

::: warning "State and context are the same thing"
State is everything your program knows. Context is the subset you send. Keeping them separate lets you hold the full history for logging and replay while sending a trimmed version to the model.
:::

::: warning "Long-term memory means a vector database"
Many useful memories are a few markdown files or a database row. Start with the simplest store that supports the reads you need. Reach for embeddings when you actually need fuzzy recall over a large corpus.
:::

## Discussion questions

- For a coding agent, list what belongs in context, in session state only, and in long-term memory.
- A user says "remember that I prefer metric units." Where should this go, and how does it get back into context next week?
- What could go wrong if the agent can write to its own long-term memory without review?
- Which parts of the context change on every call, and how does that interact with prompt caching?

## References

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025
- Anthropic docs, [Memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)
- Packer et al., [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560), 2023
- Lilian Weng, [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/), 2023 — the "Memory" section
