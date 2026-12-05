"""A dense-vector baseline that needs no model download.

Real RAG systems use a neural embedding model. Here we use L2-normalized TF-IDF
vectors and cosine similarity so the pipeline runs offline. The *shape* of the
code (embed everything, embed the query, take the nearest neighbors) is the
same; the *behavior* is not: TF-IDF only matches shared words, so it cannot
find paraphrases the way a learned embedding can.
"""

import math
from collections import Counter

import numpy as np

from chunking import Chunk
from text import tokenize


# #region vectors
class TfidfVectorIndex:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        token_lists = [tokenize(c.indexed_text) for c in chunks]
        self.vocab = {t: i for i, t in enumerate(sorted({t for toks in token_lists for t in toks}))}
        n = len(chunks)
        df = Counter(t for toks in token_lists for t in set(toks))
        # Smoothed idf, as in scikit-learn: ln((1 + n) / (1 + df)) + 1
        self.idf = np.ones(len(self.vocab))
        for term, j in self.vocab.items():
            self.idf[j] = math.log((1 + n) / (1 + df[term])) + 1
        self.matrix = np.vstack([self.embed_tokens(toks) for toks in token_lists]) if chunks else np.zeros((0, 0))

    def embed_tokens(self, tokens: list[str]) -> np.ndarray:
        vec = np.zeros(len(self.vocab))
        for term, count in Counter(tokens).items():
            j = self.vocab.get(term)
            if j is not None:  # out-of-vocabulary query words are ignored
                vec[j] = count * self.idf[j]
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def search(self, query: str, k: int = 5) -> list[tuple[str, float]]:
        """Top-k (chunk_id, cosine similarity) pairs, skipping zero similarity."""
        if not self.chunks:
            return []
        sims = self.matrix @ self.embed_tokens(tokenize(query))  # rows are unit vectors
        order = sorted(range(len(sims)), key=lambda i: (-sims[i], self.chunks[i].id))
        return [(self.chunks[i].id, float(sims[i])) for i in order[:k] if sims[i] > 0]
# #endregion vectors
