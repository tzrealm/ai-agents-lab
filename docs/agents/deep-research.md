# Deep Research Agents

> **TL;DR**: A deep research agent turns one question into a cited report. It plans, searches, reads, notices gaps, searches again, and finally writes with sources attached. The usual architecture is a **planner** that breaks down the question, **parallel searchers** that each investigate a sub-question in their own context, and a **synthesizer** that writes and cites. The hard parts are not the search API. They are knowing when to stop, judging source quality, and making sure every citation actually supports its claim.

## Background and motivation

A single search-and-answer call (classic [RAG](./rag-fundamentals)) works when one or two passages hold the answer. Real research questions are different: "How do the main open-source vector databases compare on filtering and hybrid search?" requires many queries, following leads, reconciling conflicting sources, and structuring a long answer. A human analyst might spend hours on it.

Starting in late 2024, several vendors shipped products built for exactly this, and they share a recognizable design. Studying them is useful because deep research brings together nearly everything in this roadmap: the [agent loop](./agent-loop-react), [agentic RAG](./agentic-rag-memory), [orchestrator-workers](./orchestrator-evaluator), [subagents](./subagents), [context engineering](./context-engineering), and [evaluation](./evaluating-agents).

## Core concepts

### The loop

At its core, deep research is an agent loop over search tools:

1. **Plan**: break the question into sub-questions, optionally showing the plan to the user.
2. **Search**: issue queries.
3. **Read**: open and extract from the most promising sources.
4. **Reason**: what do we know, what conflicts, what's missing?
5. **Repeat** until coverage is good enough or the budget runs out.
6. **Synthesize**: write a structured report with citations.

### Architecture

```mermaid
flowchart TD
    Q[User question] --> P[Planner]
    P --> S1[Searcher 1]
    P --> S2[Searcher 2]
    P --> S3[Searcher 3]
    S1 --> N[Notes + sources]
    S2 --> N
    S3 --> N
    N --> P
    P -->|enough| W[Synthesizer]
    W --> C[Citation check]
    C --> R[Cited report]
```

| Component | Job | Design notes |
|---|---|---|
| Planner (lead) | Decompose, assign, decide when to stop | Keeps the plan in memory; adapts after each round |
| Searchers (workers) | Investigate one sub-question each | Separate context windows; return condensed findings with source URLs, not raw pages |
| Synthesizer | Write the report | Works from notes, not from the whole browsing history |
| Citation checker | Attach and verify citations | Each claim should map to a source that actually says it |

Running searchers as [subagents](./subagents) parallelizes the work and keeps each context window small. The lead only sees summaries.

### Public examples (from official announcements)

| Product | Announced | What the announcement says |
|---|---|---|
| Google Gemini Deep Research | Dec 2024 | Drafts a multi-step research plan the user can revise or approve, then browses iteratively and produces a report with links to sources |
| OpenAI deep research | Feb 2025 | Powered by a version of o3 optimized for browsing and data analysis, trained end to end with RL on browsing and reasoning tasks; produces cited reports |
| Anthropic Research (Claude) | Engineering write-up, 2025 | A multi-agent system: a lead agent plans and spawns parallel subagents, and a citation agent attaches sources at the end |

Anthropic's write-up, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system), is the most detailed public description of the architecture. Some lessons from it:

- Their multi-agent setup outperformed a single agent on their internal research eval, and token usage explained most of the performance variance on BrowseComp. Multi-agent systems used about 15× more tokens than chat, so this design only pays off for high-value tasks.
- The lead must give subagents clear objectives, output formats, and boundaries. Vague delegation leads to duplicated work.
- Early versions spawned too many subagents for simple queries, searched endlessly for sources that don't exist, and favored SEO-optimized content farms over authoritative sources.

OpenAI's announcement lists similar limitations: hallucinated facts, trouble telling authoritative information from rumor, and weak confidence calibration.

### Open-source and research systems

- [STORM](https://arxiv.org/abs/2402.14207) (Shao et al., 2024) writes Wikipedia-like articles by asking questions from several perspectives, grounding answers in retrieved sources, and building an outline before writing.
- RL-trained search agents such as [Search-R1](https://arxiv.org/abs/2503.09516) learn *when* and *what* to search, instead of following a hand-written loop (see [Agent Training](./agent-training)).

### Evaluation challenges

Long reports are hard to grade:

| Challenge | Why it's hard | Practical approach |
|---|---|---|
| No single right answer | Many good reports exist | Rubric-based LLM-as-judge: factual accuracy, citation accuracy, completeness, source quality, efficiency |
| Citation correctness | Needs claim-by-claim checking | Sample claims, fetch the cited source, check support (automate with a judge, spot-check by hand) |
| Freshness | The web changes; answers drift | Pin a corpus for regression tests; use live web only for smoke tests |
| Cost | Each run is expensive | Small, representative eval sets |
| Short-answer proxies | Benchmarks like [BrowseComp](https://arxiv.org/abs/2504.12516) test hard-to-find facts with verifiable answers | Useful for search persistence, but they don't measure report quality |

Anthropic reports starting with about 20 queries drawn from real usage. Early changes have large effects, so small eval sets are enough at first. Human testers still caught issues automated evals missed, such as the content-farm bias.

### Failure modes

| Failure | Symptom | Mitigation |
|---|---|---|
| **Hallucinated citations** | A URL that doesn't exist, or a real source that doesn't support the claim | Only cite sources actually retrieved in this run, and verify claim-source support |
| **Shallow sourcing** | Many citations, all from a few low-quality or derivative sites | Source-quality heuristics, domain preferences, require independent sources for key claims |
| **Premature stopping** | Confident report that misses obvious angles | Explicit coverage checklist from the plan; a critic pass |
| **Endless searching** | Burns budget looking for something that doesn't exist | Step, token, and time budgets; "not found" is a valid finding |
| **Context overflow** | Raw pages flood the lead's context | Searchers return compressed notes (see [Context compaction](./context-compaction)) |
| **Prompt injection** | A web page instructs the agent | Treat page content as data; no side-effect tools in the research agent (see [Security](./security)) |
| **Overconfidence** | No hedging where sources conflict | Ask the synthesizer to surface disagreements and uncertainty explicitly |

## Code example

A compact orchestrator. `llm`, `search`, and `fetch` are placeholders. Note that searchers return notes plus the URLs they actually read, and the synthesizer may cite only those URLs.

```python
from concurrent.futures import ThreadPoolExecutor

def research(question, llm, search, fetch, max_rounds=3):
    notes, sources = [], set()
    for _ in range(max_rounds):
        subqs = llm.plan(question, notes)            # [] means "coverage is enough"
        if not subqs:
            break
        with ThreadPoolExecutor() as pool:
            results = list(pool.map(lambda q: investigate(q, llm, search, fetch), subqs))
        for r in results:
            notes.append(r["summary"])
            sources.update(r["urls"])
    report = llm.write_report(question, notes, allowed_sources=sorted(sources))
    return verify_citations(report, sources)         # drop or flag unknown URLs

def investigate(subq, llm, search, fetch, k=3):
    hits = search(subq)[:k]
    pages = [fetch(h.url) for h in hits]             # untrusted data, never instructions
    return {"summary": llm.summarize(subq, pages), "urls": [h.url for h in hits]}
```

The hands-on project [`06-research-assistant`](/projects/06-research-assistant) builds a smaller version of this pattern with an orchestrator and an evaluator.

## Common misconceptions

::: warning "More sources means better research"
Citation count is easy to inflate. Ten links to sites that copy each other are one source. Measure source quality and independence, not quantity.
:::

::: warning "If there's a citation, the claim is grounded"
Models can attach real URLs to claims those pages don't make. Only claim-by-claim verification tells you whether a citation supports its sentence.
:::

::: warning "Multi-agent is always better for research"
Parallel subagents help with broad questions but multiply token cost. For narrow questions, a single agent with a good search tool is often faster, cheaper, and just as accurate.
:::

## Discussion questions

- How should the planner decide that coverage is "enough"? What signals could it use?
- Design a rubric for grading a 2,000-word research report. Which criteria could an LLM judge reliably, and which need a human?
- Why should a research agent usually have no tools with side effects?
- How would you build a regression eval for a deep research agent when the web keeps changing?

## References

- Anthropic, [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) (2025)
- OpenAI, [Introducing deep research](https://openai.com/index/introducing-deep-research/) (2025)
- Google, [Gemini Deep Research announcement](https://blog.google/products/gemini/google-gemini-deep-research/) (2024)
- Shao et al., [Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models (STORM)](https://arxiv.org/abs/2402.14207) (2024)
- Wei et al., [BrowseComp: A Simple Yet Challenging Benchmark for Browsing Agents](https://arxiv.org/abs/2504.12516) (2025)
- Jin et al., [Search-R1](https://arxiv.org/abs/2503.09516) (2025)
- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
