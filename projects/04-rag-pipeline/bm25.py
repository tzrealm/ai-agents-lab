"""Okapi BM25 keyword retrieval in pure Python."""

import math
from collections import Counter

from chunking import Chunk
from text import tokenize


# #region bm25
class BM25Index:
    """score(q, d) = sum over query terms t of
        idf(t) * tf(t, d) * (k1 + 1) / (tf(t, d) + k1 * (1 - b + b * |d| / avgdl))
    """

    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.term_freqs = [Counter(tokenize(c.indexed_text)) for c in chunks]
        self.lengths = [sum(tf.values()) for tf in self.term_freqs]
        self.avgdl = sum(self.lengths) / len(chunks) if chunks else 0.0
        doc_freq = Counter(term for tf in self.term_freqs for term in tf)
        n = len(chunks)
        # The "+1" inside the log keeps idf positive even for very common terms.
        self.idf = {t: math.log((n - df + 0.5) / (df + 0.5) + 1) for t, df in doc_freq.items()}

    def score(self, query_terms: list[str], i: int) -> float:
        tf, length = self.term_freqs[i], self.lengths[i]
        total = 0.0
        for term in query_terms:
            f = tf.get(term, 0)
            if f == 0:
                continue
            norm = f + self.k1 * (1 - self.b + self.b * length / self.avgdl)
            total += self.idf[term] * f * (self.k1 + 1) / norm
        return total

    def search(self, query: str, k: int = 5) -> list[tuple[str, float]]:
        """Return the top-k (chunk_id, score) pairs; chunks with score 0 are skipped."""
        terms = tokenize(query)
        scored = [(self.chunks[i].id, self.score(terms, i)) for i in range(len(self.chunks))]
        scored = [s for s in scored if s[1] > 0]
        scored.sort(key=lambda s: (-s[1], s[0]))  # tie-break on id for determinism
        return scored[:k]
# #endregion bm25
