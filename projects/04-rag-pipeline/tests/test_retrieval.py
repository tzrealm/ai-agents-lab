from bm25 import BM25Index
from conftest import make_chunk
from hybrid import reciprocal_rank_fusion
from vectors import TfidfVectorIndex

CHUNKS = [
    make_chunk("a#0", "the cat sat on the mat"),
    make_chunk("b#0", "dogs chase cats and cats chase mice"),
    make_chunk("c#0", "stock markets fell sharply today"),
    make_chunk("d#0", "error code E1234 appears when the disk is full"),
]


def test_bm25_ranks_matching_chunk_first_and_skips_non_matches() -> None:
    index = BM25Index(CHUNKS)
    results = index.search("stock markets", k=4)
    assert results[0][0] == "c#0"
    assert all(cid != "a#0" for cid, _ in results)  # no shared terms -> not returned


def test_bm25_rewards_term_frequency_and_rare_terms() -> None:
    index = BM25Index(CHUNKS)
    # "cats" appears twice in b#0 and never as "cats" in a#0 ("cat").
    assert index.search("cats", k=1)[0][0] == "b#0"
    # Exact identifiers are where keyword search shines.
    assert index.search("E1234", k=1)[0][0] == "d#0"


def test_bm25_length_normalization() -> None:
    short = make_chunk("s#0", "retrieval augmented generation")
    long = make_chunk("l#0", "retrieval " + " ".join(f"filler{i}" for i in range(50)))
    index = BM25Index([short, long])
    scores = dict(index.search("retrieval", k=2))
    assert scores["s#0"] > scores["l#0"]


def test_vector_search_returns_unit_cosine_for_identical_text() -> None:
    index = TfidfVectorIndex(CHUNKS)
    cid, sim = index.search("stock markets fell sharply today", k=1)[0]
    assert cid == "c#0"
    assert abs(sim - 1.0) < 1e-9
    assert index.search("quantum chromodynamics", k=3) == []  # out of vocabulary


def test_rrf_matches_hand_computed_scores() -> None:
    fused = dict(reciprocal_rank_fusion([["x", "y", "z"], ["y", "w"]], k=60))
    assert fused["y"] == 1 / 62 + 1 / 61
    assert fused["x"] == 1 / 61
    assert fused["w"] == 1 / 62
    assert fused["z"] == 1 / 63


def test_rrf_order_rewards_agreement_and_is_deterministic() -> None:
    fused = reciprocal_rank_fusion([["x", "y", "z"], ["y", "w"]], k=60)
    assert [cid for cid, _ in fused] == ["y", "x", "w", "z"]
    # Ties (same ranks in mirrored lists) break alphabetically.
    assert [cid for cid, _ in reciprocal_rank_fusion([["b", "a"], ["a", "b"]])] == ["a", "b"]


def test_hybrid_on_sample_corpus(corpus_retriever) -> None:
    hits = corpus_retriever.search("How should a tool error be returned to the model?", k=3)
    assert hits[0].chunk.doc_id == "agent-loop"
    assert set(hits[0].ranks) == {"bm25", "vector"}
