import pytest

from search import SearchIndex, run_search_tool


@pytest.fixture(scope="module")
def index() -> SearchIndex:
    return SearchIndex.from_dir()


def test_corpus_loads(index: SearchIndex) -> None:
    assert len(index.docs) >= 6
    assert all(doc.title and doc.body for doc in index.docs)


def test_relevant_doc_ranks_first(index: SearchIndex) -> None:
    assert index.search("evaluator stopping criteria rounds")[0].doc.doc_id == "evaluator-loops"
    assert index.search("token cost of subagents")[0].doc.doc_id == "token-costs"


def test_search_is_deterministic(index: SearchIndex) -> None:
    assert index.search("parallel breadth") == index.search("parallel breadth")


def test_tool_output_format_and_errors(index: SearchIndex) -> None:
    text, ids = run_search_tool(index, {"query": "human review subagents", "k": 2})
    assert len(ids) == 2
    assert text.splitlines()[0].startswith(f"[{ids[0]}] ")
    assert run_search_tool(index, {"query": "zzzqqq"}) == ("No results.", [])
    with pytest.raises(ValueError):
        run_search_tool(index, {"query": "  "})
