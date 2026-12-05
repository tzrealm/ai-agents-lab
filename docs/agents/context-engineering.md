# Context Engineering

> **TL;DR**: Context engineering is deciding, on every model call, which tokens go in: instructions, tool definitions, examples, retrieved data, tool results, history. Context is a finite *attention budget*: models get less reliable as inputs grow (**context rot**). So the goal is the smallest set of high-signal tokens that gets the job done. Load data *just in time* through tools rather than preloading everything.

## Background and motivation

Prompt engineering focused on wording one instruction well. Agents changed the problem. An agent's input is assembled anew on every step from many sources: a system prompt, a dozen tool schemas, a growing history, file contents, search results. Most of those tokens weren't written by you; they came from tools. Over a long run, what you leave *out* matters as much as what you put in.

Anthropic's engineering post [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) (September 2025) frames context engineering as the natural successor to prompt engineering. It describes the work as curating and maintaining the best set of tokens during inference. This article walks through the parts of the context and the main techniques.

## Core concepts

### Context is an attention budget

Bigger context windows don't make context free. Two lines of evidence:

- **Lost in the middle** ([Liu et al., 2023, arXiv:2307.03172](https://arxiv.org/abs/2307.03172)): on multi-document QA and key-value retrieval, performance was often highest when the relevant information was at the beginning or end of the input, and dropped significantly when it sat in the middle. This held even for models built for long contexts.
- **Context rot** ([Chroma technical report, 2025](https://www.trychroma.com/research/context-rot)): across 18 models, performance became less reliable as input length grew, even on simple tasks. Distractors and how the information was presented mattered, not just whether it was present.

Anthropic's post uses the term *context rot* for the same effect and treats context as a finite resource with diminishing returns: every token draws down the model's attention. In practice, a focused 10k-token context often beats a 100k-token context that contains the same answer plus noise.

### The parts of the context

```mermaid
flowchart LR
    SP[System prompt] --> CW((Context))
    TD[Tool definitions] --> CW
    EX[Examples] --> CW
    RD[Retrieved data] --> CW
    TR[Tool results] --> CW
    HI[History] --> CW
    CW --> M[Model call]
```

| Part | Good practice | Common failure |
|---|---|---|
| **System prompt** | The "right altitude": specific enough to guide behavior, general enough to leave room for judgment. Clear sections (role, how to work, output format) | Brittle if-else rules for every case, *or* vague one-liners |
| **Tool definitions** | Few, distinct tools with clear names and descriptions; token-efficient results ([Tool Design](./tool-design)) | Many overlapping tools, so the model can't tell which to use |
| **Examples** | A few diverse, canonical examples | A long list of edge cases stuffed into the prompt |
| **Retrieved data** | Only what this step needs, with source labels | Whole documents "just in case" |
| **Tool results** | Concise, structured, paginated, with useful error messages | Raw 50 KB JSON dumps |
| **History** | Recent turns verbatim, older turns compacted | Everything forever |

The "right altitude" phrase and the examples advice both come from the Anthropic post. The rest is widely shared practice.

### Just-in-time retrieval vs preloading

There are two broad strategies for getting knowledge into context:

- **Preloading**: retrieve everything that might be relevant up front (classic RAG) and put it in the prompt.
- **Just in time**: give the agent lightweight *references* (file paths, URLs, query tools) and let it load data with tools when it decides it needs it.

| | Preloading | Just in time |
|---|---|---|
| Latency | One retrieval, then fast steps | Extra tool calls during the run |
| Token use | High, and much of it may be unused | Only what was actually needed |
| Freshness | Snapshot at start | Reads current data |
| Failure mode | Noise, context rot | Agent doesn't know what to look for |
| Good for | Small, stable, always-relevant context | Large corpora, codebases, exploratory tasks |

Anthropic's post describes Claude Code as a **hybrid**: some context (like project instruction files) is loaded up front, and the rest is explored with tools such as file search as needed. Hybrid is the usual answer. Preload what is small and always needed; expose everything else through tools.

### What to leave out

Deciding what *not* to send is the core skill. Candidates for removal:

- **Stale tool results**: once the agent has read a file and acted on it, the raw content can often go. Re-reading is cheap. The project clears old tool results first, before summarizing anything.
- **Redundant instructions**: the same rule stated three times in different places.
- **Unused tools**: tool definitions cost tokens on every call and add decision noise. Load tool sets per task, or load tools on demand ([Skills](./skills), [MCP](./mcp)).
- **Bookkeeping**: counters, internal IDs, debug info. Keep them in state, not context.
- **Untrusted text you don't need**: every web page or email you include is also a [prompt injection](./security) surface.

### Context engineering for long tasks

When a task outgrows one context window, the Anthropic post names three techniques:

1. **Compaction**: summarize the history and continue with the summary ([Context Compaction](./context-compaction)).
2. **Structured note-taking**: the agent writes notes outside the context and reads them back ([Context, State, and Memory](./context-state-memory)).
3. **Sub-agent architectures**: delegate focused subtasks to sub-agents with clean contexts, which return condensed results ([Subagents](./subagents)).

### Stable prefixes and caching

Context layout also affects cost. Prompt caching typically works on an identical *prefix* of the input. So put stable parts first (system prompt, tool definitions) and changing parts last, and avoid rewriting the system prompt every turn. Injecting a live todo list into the system prompt is convenient, but it breaks the cached prefix on every update. The project instead returns the todo list in tool results and pins it into compaction summaries.

## Code example

Assemble context deliberately, from stable to volatile, with explicit choices about what's included:

```python
def build_request(task, history, tools, retriever=None):
    system = SYSTEM_PROMPT                                  # stable: cached prefix
    tool_specs = [t.spec() for t in tools.for_task(task)]   # only tools this task needs
    messages = [{"role": "user", "content": task}]
    if retriever:                                           # small, always-relevant preload
        docs = retriever.top_k(task, k=3)
        messages[0]["content"] += "\n\n" + "\n\n".join(
            f"<doc source='{d.source}'>{d.text[:2000]}</doc>" for d in docs)
    messages += history                                     # already compacted upstream
    return {"system": system, "tools": tool_specs, "messages": messages}
```

The project's `SYSTEM_PROMPT` in `agent.py` and the tool descriptions in `tools.py` are small examples of the "right altitude." See [`03-react-agent`](/projects/03-react-agent).

## Common misconceptions

::: warning "A 1M-token window means I don't need to choose"
Capacity is not attention. Long, noisy contexts degrade reliability and cost more per call. Use the room for what's relevant, not for everything.
:::

::: warning "More instructions make the agent more reliable"
Past a point, extra rules conflict, get ignored, or crowd out the task. Prefer a clear, well-structured prompt plus good tools and examples.
:::

::: warning "Context engineering is a one-time prompt design"
The context changes on every step. Most of the work is in the policies: what tool results look like, when to clear or summarize, what to retrieve and when.
:::

## Discussion questions

- Take an agent you've used. What fraction of its context on step 20 is still useful? How would you measure it?
- When would you preload documents rather than letting the agent search for them?
- Your agent has 40 tools. What are three ways to reduce what the model sees on each call?
- How would you test whether a change to the system prompt made the agent better or just different? ([Eval-Driven Development](./eval-driven-development))

## References

- Anthropic, [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), 2025
- Liu et al., [Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172), 2023 (TACL)
- Hong, Troynikov, Huber, [Context Rot: How Increasing Input Tokens Impacts LLM Performance](https://www.trychroma.com/research/context-rot), Chroma, 2025
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
