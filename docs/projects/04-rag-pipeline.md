# Project: RAG Pipeline (`04-rag-pipeline`)

> **TL;DR**: A complete retrieval-augmented QA pipeline in a few hundred lines of Python that runs offline: overlapping chunks with citable ids, BM25, a TF-IDF vector baseline, hybrid search with reciprocal rank fusion, and answers with citations. Then the retriever becomes a `search` tool and the model decides when to use it.

- **Code**: [`projects/04-rag-pipeline`](https://github.com/tzrealm/ai-agents-lab/tree/main/projects/04-rag-pipeline)
- **Read first**: [RAG Fundamentals](/agents/rag-fundamentals), [Advanced Retrieval](/agents/advanced-retrieval), [Agentic RAG and Memory Architectures](/agents/agentic-rag-memory)

## What you'll build

```mermaid
flowchart LR
    D[corpus/*.md] --> C["Chunks (doc#n)"]
    C --> B[BM25 index]
    C --> V[TF-IDF vectors]
    Q[Question] --> B
    Q --> V
    B --> F[RRF fusion]
    V --> F
    F --> P[Tagged sources]
    P --> G[Generator]
    G --> A[Answer + citations]
```

| Mode | What happens |
|---|---|
| `bm25` / `vector` / `hybrid` | Classic RAG: always retrieve top-k, then generate once |
| `agentic` | The model gets a `search` tool and decides whether, what, and how often to search |

Everything runs without network access or an API key. The "generator" defaults to an extractive stand-in that quotes the best-matching sentences; with `ANTHROPIC_API_KEY` set, Claude generates instead.

## Run it

```bash
cd projects/04-rag-pipeline
uv sync
uv run python main.py "How should an agent handle a failing tool?"
uv run python main.py --mode agentic "What is episodic memory?"
uv run python main.py --docs "What is a harness?"   # index this wiki instead
uv run pytest
```

The output shows each hit's fused score and its rank in each retriever, so you can see where BM25 and vectors agree and disagree.

No API key? See [Running Projects with a Local Model (Ollama)](/projects/local-models).

## Walkthrough

### 1. Chunking with overlap

Documents are split into word windows. Each window shares `overlap` words with the previous one, so a sentence cut at one boundary appears whole in the neighboring chunk. Chunk ids are `doc#n`, stable across runs — that is what answers cite.

<<< @/../projects/04-rag-pipeline/chunking.py#chunking

The document title is stored on every chunk and prepended at index time (`Chunk.indexed_text`). It is a tiny version of the idea behind contextual retrieval: a chunk that says "It needs explicit stop conditions" is much easier to find if it also says which document it came from.

### 2. BM25

BM25 rewards terms that are frequent in the chunk, rare across the corpus, and appear in short chunks. See [RAG Fundamentals](/agents/rag-fundamentals) for the formula.

<<< @/../projects/04-rag-pipeline/bm25.py#bm25

### 3. A vector baseline without a model download

Real systems embed text with a neural model. To stay offline we use L2-normalized TF-IDF vectors: the code has the same shape (embed corpus, embed query, nearest neighbors by cosine), but it only matches shared words. Keep that limitation in mind when comparing modes.

**TF-IDF** (term frequency–inverse document frequency) gives a term a high weight when it is frequent in this chunk but rare across the corpus. We use the smoothed variant from [scikit-learn](https://scikit-learn.org/stable/modules/feature_extraction.html#tfidf-term-weighting):

$$\text{tf-idf}(t,d)=\text{tf}(t,d)\cdot\left(\ln\frac{1+n}{1+\text{df}(t)}+1\right)$$

where $\text{tf}(t,d)$ is how often term $t$ occurs in chunk $d$, $n$ is the number of chunks, and $\text{df}(t)$ is how many chunks contain $t$. For example, with $n = 100$:

| Term | tf | df | idf | tf-idf |
|---|---|---|---|---|
| the | 5 | 100 | 1.0 | 5.0 |
| refund | 3 | 4 | 4.0 | 12.0 |

"the" occurs more often, but it is in every chunk, so "refund" gets the higher weight. Each vocabulary term is one dimension of the vector, and its tf-idf weight is the value in that dimension. After L2 normalization every non-zero vector has length 1, so the dot product in `search` is the cosine similarity.

<<< @/../projects/04-rag-pipeline/vectors.py#vectors

### 4. Reciprocal rank fusion

BM25 scores and cosine similarities live on different scales. RRF ignores scores and only uses ranks, so there is nothing to normalize:

<<< @/../projects/04-rag-pipeline/hybrid.py#rrf

The retriever runs both indexes, fuses their candidate lists, and records each hit's per-retriever rank for display:

<<< @/../projects/04-rag-pipeline/hybrid.py#hybrid

### 5. Sources and citations

Retrieved chunks are wrapped in tags that carry their id, and the system prompt asks for `[doc#n]` citations. Because ids are structured, citations can be checked mechanically: any cited id that was never retrieved is a red flag.

<<< @/../projects/04-rag-pipeline/rag.py#prompt

<<< @/../projects/04-rag-pipeline/rag.py#citations

### 6. Agentic mode: retrieval as a tool

The same retriever becomes a tool. The description tells the model what it returns and when to search again:

<<< @/../projects/04-rag-pipeline/agentic.py#tool

The loop is the manual tool-use loop from earlier stages: append the assistant turn, run every `tool_use` block, send **all** results back in **one** user message, and stop on `end_turn`. Bad tool input becomes an `is_error` result instead of a crash.

<<< @/../projects/04-rag-pipeline/agentic.py#loop

Offline, `RuleBasedLLM` plays the model: it searches once for content questions and skips retrieval for small talk. Tests use `ScriptedLLM` to replay exact responses — parallel searches, unknown tools, `max_tokens`, `refusal` — so every branch of the loop is covered without an API key.

## Experiments to try

| Experiment | What to look for |
|---|---|
| `--chunk-size 20 --overlap 0` vs `--chunk-size 150` | Precise-but-fragmented vs complete-but-diluted hits |
| Compare `--mode bm25` and `--mode vector` on "E1234"-style identifiers vs paraphrased questions | Where each retriever wins; why TF-IDF still can't match paraphrases |
| Change `rrf_k` in `Retriever` to 1 and 1000 | How strongly the top rank dominates the fused order |
| `--docs` | How Markdown tables and lists hurt naive word-window chunking |
| Build 20 questions with known answer chunks | Measure recall@k per mode — your first retrieval eval |
| Agentic mode with a real model and a two-part question | Does it issue one search or several? |

## Discussion questions

- The extractive generator can only quote. What failure modes appear once a real LLM paraphrases instead — and how would you check faithfulness?
- When should the agent *not* search? How would you test that it doesn't over-retrieve?
- Neighboring overlapping chunks are often retrieved together. Should you merge them before generation?
