from conftest import make_chunk
from rag import (
    answer_question,
    check_citations,
    extract_citations,
    extractive_answer,
    format_sources,
    parse_sources,
)


def test_format_and_parse_sources_round_trip() -> None:
    chunks = [make_chunk("doc#0", "First text.", "Doc"), make_chunk("other/doc#3", "Second.", "Other")]
    formatted = format_sources(chunks)
    assert '<source id="doc#0" title="Doc">\nFirst text.\n</source>' in formatted
    assert parse_sources(formatted) == [("doc#0", "First text."), ("other/doc#3", "Second.")]


def test_extract_citations_dedupes_in_order() -> None:
    answer = "A [b#1]. B [agents/x#0] and again [b#1]. Not a citation: [link](url)."
    assert extract_citations(answer) == ["b#1", "agents/x#0"]


def test_check_citations_flags_unknown_ids() -> None:
    check = check_citations("Claim [a#0]. Other claim [z#9].", {"a#0", "b#0"})
    assert check.unknown == ["z#9"]
    assert not check.ok
    assert check_citations("Claim [a#0].", {"a#0"}).ok
    assert not check_citations("No citations at all.", {"a#0"}).ok


def test_extractive_answer_cites_source_of_best_sentence() -> None:
    sources = [("x#0", "Cats are mammals. Stocks fell."), ("y#0", "BM25 is a ranking function.")]
    answer = extractive_answer("What is BM25?", sources)
    assert answer == "BM25 is a ranking function. [y#0]"
    assert extractive_answer("quantum gravity", sources) == "I could not find this in the corpus."


def test_answer_question_offline_has_valid_citations() -> None:
    chunks = [make_chunk("r#0", "Hybrid search merges BM25 and vector results with fusion.")]
    answer = answer_question("What does hybrid search merge?", chunks)
    assert check_citations(answer, {"r#0"}).ok
