"""Hybrid retrieval: run BM25 and vector search, then merge with RRF."""

from collections import defaultdict
from dataclasses import dataclass, field

from bm25 import BM25Index
from chunking import Chunk
from vectors import TfidfVectorIndex


# #region rrf
def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Merge ranked lists of ids: score(d) = sum over lists of 1 / (k + rank),
    with rank starting at 1. Only ranks are used, so the retrievers' raw scores
    (BM25 points vs cosine similarity) never need to be put on one scale."""
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda s: (-s[1], s[0]))
# #endregion rrf


@dataclass
class Hit:
    chunk: Chunk
    score: float
    # Rank in each underlying retriever (None = not in its candidate list).
    ranks: dict[str, int | None] = field(default_factory=dict)


class Retriever:
    """Wraps both indexes. mode is "bm25", "vector", or "hybrid"."""

    MODES = ("bm25", "vector", "hybrid")

    def __init__(self, chunks: list[Chunk], rrf_k: int = 60) -> None:
        self.by_id = {c.id: c for c in chunks}
        self.bm25 = BM25Index(chunks)
        self.vectors = TfidfVectorIndex(chunks)
        self.rrf_k = rrf_k

    # #region hybrid
    def search(self, query: str, k: int = 4, mode: str = "hybrid", candidates: int = 20) -> list[Hit]:
        if mode not in self.MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {self.MODES}")
        lists = {
            "bm25": [cid for cid, _ in self.bm25.search(query, candidates)],
            "vector": [cid for cid, _ in self.vectors.search(query, candidates)],
        }
        if mode == "hybrid":
            fused = reciprocal_rank_fusion(list(lists.values()), self.rrf_k)
        else:
            raw = self.bm25 if mode == "bm25" else self.vectors
            fused = raw.search(query, candidates)

        def rank_in(name: str, cid: str) -> int | None:
            return lists[name].index(cid) + 1 if cid in lists[name] else None

        return [
            Hit(self.by_id[cid], score, {name: rank_in(name, cid) for name in lists})
            for cid, score in fused[:k]
        ]
    # #endregion hybrid
