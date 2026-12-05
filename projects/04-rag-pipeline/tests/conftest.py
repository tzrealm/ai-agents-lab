from pathlib import Path

import pytest

from chunking import Chunk, chunk_corpus, load_corpus
from hybrid import Retriever


def make_chunk(cid: str, text: str, title: str = "") -> Chunk:
    doc_id = cid.split("#")[0]
    return Chunk(cid, doc_id, title, text, 0, len(text.split()))


@pytest.fixture(scope="session")
def corpus_retriever() -> Retriever:
    docs = load_corpus(Path(__file__).resolve().parent.parent / "corpus")
    return Retriever(chunk_corpus(docs))
