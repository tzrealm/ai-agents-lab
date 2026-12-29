# Advanced Retrieval

> **TL;DR**: Most RAG failures are retrieval failures, and each has a targeted fix. Combine keyword and vector search (**hybrid search**) and merge them with **reciprocal rank fusion**. Give chunks back the context they lost when they were cut out (**contextual retrieval**). Transform vague queries before searching (**query rewriting**, **HyDE**). Use a graph of entities and community summaries for corpus-wide questions (**GraphRAG**). Narrow the search space with **metadata filters**. Add these one at a time, measured against an eval set.

## Background and motivation

The basic pipeline from [RAG Fundamentals](./rag-fundamentals) — chunk, embed, top-k, generate — works surprisingly well on demos and then fails in recognizable ways:

| Failure | Example | Technique |
|---|---|---|
| Embeddings miss exact terms | "What does error `E1234` mean?" | Hybrid search (BM25 + vectors) |
| Chunk lacks context | Chunk says "revenue grew 3%" — which company, which quarter? | Contextual retrieval |
| Query doesn't look like the answer | "it keeps timing out, why?" after ten turns of chat | Query rewriting, HyDE |
| Question is about the whole corpus | "What are the main themes across these reports?" | GraphRAG |
| Right topic, wrong scope | Answer from an old version, or another customer's data | Metadata filtering |

None of these is free. Each adds latency, cost, or indexing complexity, so diagnose which failure you actually have first — with a retrieval eval (recall@k on labeled questions), not by eyeballing a few queries.

## Core concepts

### Hybrid search and reciprocal rank fusion

Keyword search (BM25) and vector search fail differently: BM25 nails exact identifiers but misses paraphrases; embeddings catch paraphrases but blur exact strings. Running both and merging the results usually beats either alone.

The merging problem: BM25 scores are unbounded positive numbers, cosine similarities are in $[-1, 1]$, and their distributions differ per query. Adding them requires normalization, and the right weights vary.

**Reciprocal rank fusion** (RRF, [Cormack, Clarke & Büttcher, 2009](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf)) sidesteps this by using only ranks:

$$\text{RRF}(d) = \sum_{r \in R} \frac{1}{k + \text{rank}_r(d)}$$

where $R$ is the set of rankings, $\text{rank}_r(d)$ starts at 1, and a document missing from a ranking contributes nothing for it. The constant $k$ damps the advantage of the very top ranks; the paper fixed $k = 60$ in a pilot and reported that the exact choice was not critical. A document ranked well by *both* retrievers rises to the top, even if neither ranked it first.

```mermaid
flowchart LR
    Q[Query] --> B[BM25 top-N]
    Q --> V[Vector top-N]
    B --> F["RRF (ranks only)"]
    V --> F
    F --> K[Top-k to LLM]
    F -.-> R["Rerank (optional)"]
    R -.-> K
```

### Contextual retrieval

Chunking strips context. A chunk that says "The company's revenue grew by 3% over the previous quarter" doesn't say which company or quarter, so neither BM25 nor embeddings can match it to a question that names them.

Anthropic's [Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (September 2024) fixes this at indexing time: for each chunk, an LLM is given the **whole document plus the chunk** and asked for a short context that situates the chunk in the document. That context (usually 50–100 tokens, per the post) is prepended to the chunk before building **both** the embedding index ("contextual embeddings") and the BM25 index ("contextual BM25").

Reported results on Anthropic's own evaluation sets, measured as top-20 retrieval failure rate (1 − recall@20):

| Setup | Failure rate | Reduction |
|---|---|---|
| Standard embeddings | 5.7% | — |
| Contextual embeddings | 3.7% | 35% |
| Contextual embeddings + contextual BM25 | 2.9% | 49% |
| … + reranking | 1.9% | 67% |

Two practical notes from the post: prompt caching makes this affordable because the document is cached once and reused for each of its chunks (they estimate a one-time cost of USD 1.02 per million document tokens with Claude 3 Haiku), and the gains varied by embedding model and dataset — so run your own evals. The post also notes that for knowledge bases under about 200,000 tokens, putting everything in the prompt may be simpler than retrieval at all.

### Query transformation

The user's words are often a poor search query. Transform them before retrieval:

- **Rewriting**: turn a conversational turn into a standalone query ("why does *it* time out?" → "why does the payment webhook time out?"), expand acronyms, fix typos. Ma et al. ([2023](https://arxiv.org/abs/2305.14283)) frame this as *Rewrite-Retrieve-Read* and train a small rewriter model for it; in practice a prompted LLM call is a common starting point.
- **Decomposition**: split a multi-part question into sub-queries and retrieve for each. This shades into [agentic RAG](./agentic-rag-memory), where the agent decides which sub-queries to run.
- **HyDE** (Hypothetical Document Embeddings, [Gao et al., 2022](https://arxiv.org/abs/2212.10496)): ask an LLM to *write a hypothetical answer*, embed that, and search for real documents near it. The idea is that a fake answer looks more like the real answer than the question does; the encoder's dense "bottleneck" tends to keep the relevant gist and lose invented specifics. The paper reports strong zero-shot results without relevance labels.

All of these add an LLM call before retrieval — extra latency and a new place for errors. HyDE in particular can steer retrieval toward the model's prior beliefs if those are wrong for your domain.

### GraphRAG

Standard RAG retrieves passages that match a question. It struggles with **global questions** whose answer isn't in any one passage: "What are the main themes in this dataset?"

Microsoft's GraphRAG ([Edge et al., 2024](https://arxiv.org/abs/2404.16130)) builds a different index:

1. Split the corpus into text units.
2. Use an LLM to extract **entities, relationships, and claims**, forming a knowledge graph.
3. Cluster the graph hierarchically into **communities** (the implementation uses the Leiden algorithm).
4. Have an LLM pre-generate a **summary of each community**, bottom-up.

At query time, **global search** maps the question over community summaries to produce partial answers, then reduces them into a final answer. The [GraphRAG docs](https://microsoft.github.io/graphrag/) also describe **local search** (start from entities in the question and expand to neighbors), **DRIFT search** (local search enriched with community information), and **basic search** (plain top-k vector RAG). The paper reports gains in comprehensiveness and diversity over conventional RAG on global sensemaking questions over corpora around a million tokens.

The trade-off: indexing runs LLM calls over the whole corpus, so it costs far more and takes longer to rebuild than embedding chunks. Reach for it when your users really ask corpus-level questions.

### Metadata filtering

Often the best retrieval improvement is searching *less*. Attach structured metadata to chunks — source, product, version, date, language, tenant, access permissions — and filter on it:

- **Pre-filtering** restricts the candidate set before similarity search: precise, but some ANN indexes slow down or lose recall with very selective filters.
- **Post-filtering** retrieves top-N and then drops non-matching hits: simple, but can leave you with too few results.

Filters can come from the application (the user's tenant and permissions — always enforce these in code, never by asking the model) or be extracted from the query by an LLM ("in the 2024 docs" → `year = 2024`).

### What to try first

| Situation | Start with |
|---|---|
| Lots of identifiers, codes, names | Hybrid search + RRF |
| Chunks only make sense inside their document | Contextual retrieval (or at least prepend titles/headings) |
| Multi-turn chat or vague queries | Query rewriting |
| Questions about the whole corpus | GraphRAG or precomputed summaries |
| Multiple versions, tenants, or permissions | Metadata filtering |
| Good recall@50 but poor recall@5 | Reranking |

## Code example

RRF and a contextual-retrieval indexing step, in outline:

```python
def rrf(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)

def contextualize(document: str, chunk: str, llm) -> str:
    # Cache the document part of the prompt: it is identical for every chunk.
    context = llm(f"<document>{document}</document>\n<chunk>{chunk}</chunk>\n"
                  "Give a short context that situates this chunk within the document, "
                  "to improve search retrieval. Answer only with the context.")
    return f"{context}\n{chunk}"   # index THIS text in both BM25 and the vector store
```

Hands-on: [`04-rag-pipeline`](/projects/04-rag-pipeline) implements BM25, a vector baseline, and RRF, and prepends document titles to chunks as a minimal form of contextualization. Extending it to full contextual retrieval is one of the suggested experiments.

## Common misconceptions

::: warning "Hybrid search needs carefully tuned score weights"
Weighted score fusion does, because BM25 and cosine scores live on different scales. RRF uses only ranks, so it works without normalization — a robust default before you tune anything.
:::

::: warning "GraphRAG is a strictly better RAG"
It targets a different question type (corpus-wide sensemaking) at a much higher indexing cost. For "find the passage that answers this," plain or hybrid retrieval is usually enough — GraphRAG's own docs keep a basic vector search mode for that.
:::

::: warning "HyDE and query rewriting always help"
They add an LLM call and can introduce errors: a rewrite can drop a crucial term, and a hypothetical answer can pull retrieval toward plausible but wrong content. Measure on your data.
:::

::: warning "The model will respect access control if I tell it to"
Permissions must be enforced as retrieval filters in code. Anything retrieved can end up in the answer, and instructions in the prompt are not a security boundary — see [Security](./security).
:::

::: warning "The published numbers will transfer to my corpus"
Results like the contextual-retrieval failure-rate reductions were measured on specific datasets, embedding models, and settings. Use them to pick what to try, then measure on your own eval set.
:::

## Discussion questions

- Look at ten failed queries from a RAG system you know. Which row of the failure table does each fall into?
- When would you prefer weighted score fusion over RRF?
- How would you decide whether your users' questions are "local" or "global" enough to justify GraphRAG?
- Which metadata would you need on chunks to answer "what changed in version 3?" correctly?

## References

- Cormack, Clarke & Büttcher, [Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf), SIGIR 2009
- Anthropic, [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval), 2024
- Gao et al., [Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496) (HyDE), 2022
- Ma et al., [Query Rewriting for Retrieval-Augmented Large Language Models](https://arxiv.org/abs/2305.14283), 2023
- Edge et al., [From Local to Global: A Graph RAG Approach to Query-Focused Summarization](https://arxiv.org/abs/2404.16130), 2024
- Microsoft, [GraphRAG documentation](https://microsoft.github.io/graphrag/)
- Robertson & Zaragoza, [The Probabilistic Relevance Framework: BM25 and Beyond](https://www.nowpublishers.com/article/Details/INR-019), 2009
