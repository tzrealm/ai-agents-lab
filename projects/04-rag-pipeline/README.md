# 04 · RAG Pipeline

> Retrieval-augmented QA over a small Markdown corpus, built from scratch and fully offline: chunking with overlap, BM25, a TF-IDF vector baseline, hybrid search with reciprocal rank fusion, answers with chunk-id citations — then the same retriever exposed as a `search` tool so the model decides when to retrieve.

- **Related articles**:
  - RAG Fundamentals: [English](../../docs/agents/rag-fundamentals.md) · [中文](../../docs/zh/agents/rag-fundamentals.md)
  - Advanced Retrieval: [English](../../docs/agents/advanced-retrieval.md) · [中文](../../docs/zh/agents/advanced-retrieval.md)
  - Agentic RAG and Memory Architectures: [English](../../docs/agents/agentic-rag-memory.md) · [中文](../../docs/zh/agents/agentic-rag-memory.md)
  - Companion walkthrough: [English](../../docs/projects/04-rag-pipeline.md) · [中文](../../docs/zh/projects/04-rag-pipeline.md)
- **Prerequisites**: Python basics; the tool-calling loop from stage 2/3 helps for `agentic.py`
- **Learning goals**:
  - [ ] Implement chunking with overlap and stable, citable chunk ids
  - [ ] Implement BM25 by hand and see why it wins on exact terms and identifiers
  - [ ] Build a vector-search baseline (TF-IDF + cosine) and see what it can and cannot match
  - [ ] Fuse rankings with reciprocal rank fusion (RRF) without normalizing scores
  - [ ] Format sources so answers can cite them, and check citations mechanically
  - [ ] Turn retrieval into a tool and let the model decide when and what to search

## Layout

| File | What it does |
|---|---|
| `corpus/` | Seven short, original Markdown docs about agent concepts |
| `text.py` | Tokenizer + tiny stopword list shared by both retrievers |
| `chunking.py` | Loads `.md` files, splits them into overlapping word windows (`doc#n` ids) |
| `bm25.py` | Okapi BM25 in pure Python |
| `vectors.py` | TF-IDF vectors with numpy, cosine similarity (stand-in for neural embeddings) |
| `hybrid.py` | Reciprocal rank fusion + a `Retriever` with `bm25` / `vector` / `hybrid` modes |
| `rag.py` | Source formatting, citation extraction/checking, offline extractive answerer |
| `llm.py` | Fake (scripted) and real (Anthropic) providers with the same interface |
| `agentic.py` | The `search` tool and the manual tool-use loop |
| `main.py` | CLI demo |

## Run

```bash
cd projects/04-rag-pipeline
uv sync
uv run python main.py "How should an agent handle a failing tool?"
uv run python main.py --mode bm25 "What is reciprocal rank fusion?"
uv run python main.py --mode vector "Why use overlapping chunks?"
uv run python main.py --mode agentic "What is episodic memory?"
uv run python main.py --docs "What is a harness?"              # index this wiki's English docs/
uv run python main.py --chunk-size 30 --overlap 0 "..."          # experiment with chunking
uv run pytest
```

Everything runs offline by default: retrieval is local, and the "generator" is an extractive stand-in that quotes the best-matching sentences with citations. In agentic mode without a key, a rule-based policy (`RuleBasedLLM`) drives the loop.

**Optional real model**: set `ANTHROPIC_API_KEY` (and optionally `AGENT_MODEL`, default `claude-opus-5-5`). With `--provider auto` (default) the key switches generation to Claude; `--provider offline` forces offline mode. Never commit keys.

No API key? See [Running Projects with a Local Model (Ollama)](../../docs/projects/local-models.md) · [中文](../../docs/zh/projects/local-models.md).

## Experiment log

| Date | Change | Result / observation |
|---|---|---|
| | Default settings (60-word chunks, 15 overlap, k=4, RRF k=60) | Sample corpus: 7 docs → 23 chunks; tool-error question puts `agent-loop#2` first in both retrievers |
| | `--docs` on this wiki | Markdown tables and checklists produce noisy chunks — a case for structure-aware chunking |
| | | |

## Questions to explore

- Overlap means neighboring chunks repeat text. When both are retrieved, you waste context. How would you de-duplicate or merge adjacent hits?
- Write a question that BM25 gets right and TF-IDF vectors get wrong, and vice versa. What would a real embedding model change?
- Change `rrf_k` from 60 to 1 and to 1000. How does the fused order change, and why?
- Add a `--contextual` flag that prepends a one-sentence document summary to each chunk before indexing (see Contextual Retrieval in the Advanced Retrieval article). Does it help on `--docs`?
- Build a 20-question eval set with known answer chunks and measure recall@k for each mode.
- Ask a two-part question in agentic mode with a real model. Does it issue one search or two?
