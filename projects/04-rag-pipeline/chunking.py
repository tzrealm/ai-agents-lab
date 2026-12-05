"""Load Markdown documents and split them into overlapping chunks."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    """A retrievable piece of a document.

    `id` is what answers cite, e.g. "agent-loop#1" = second chunk of agent-loop.md.
    `title` is the document's first heading; we prepend it when indexing so a
    chunk like "It needs explicit stop conditions" still matches "agent loop".
    """

    id: str
    doc_id: str
    title: str
    text: str
    start_word: int
    end_word: int

    @property
    def indexed_text(self) -> str:
        return f"{self.title}\n{self.text}" if self.title else self.text


# #region chunking
def chunk_words(words: list[str], size: int, overlap: int) -> list[tuple[int, int]]:
    """Return [start, end) word windows of `size` words, each sharing `overlap`
    words with the previous one. The last window may be shorter."""
    if size <= 0:
        raise ValueError("size must be positive")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and smaller than size")
    if not words:
        return []
    step = size - overlap
    windows = []
    start = 0
    while True:
        end = min(start + size, len(words))
        windows.append((start, end))
        if end == len(words):
            break
        start += step
    return windows


def chunk_document(doc_id: str, text: str, size: int = 60, overlap: int = 15) -> list[Chunk]:
    """Split one Markdown document into word-window chunks with stable ids."""
    lines = text.splitlines()
    title = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("# ")), "")
    # Drop the title line from the body; it is attached to every chunk instead.
    body = "\n".join(ln for ln in lines if not ln.startswith("# "))
    words = body.split()
    return [
        Chunk(f"{doc_id}#{i}", doc_id, title, " ".join(words[s:e]), s, e)
        for i, (s, e) in enumerate(chunk_words(words, size, overlap))
    ]
# #endregion chunking


def load_corpus(root: Path, exclude: tuple[str, ...] = ()) -> dict[str, str]:
    """Read every *.md file under `root`. Keys are paths relative to root
    without the extension (e.g. "agents/core-components")."""
    docs = {}
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root).with_suffix("").as_posix()
        if any(rel == ex or rel.startswith(ex + "/") for ex in exclude):
            continue
        docs[rel] = path.read_text(encoding="utf-8")
    return docs


def chunk_corpus(docs: dict[str, str], size: int = 60, overlap: int = 15) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc_id, text in docs.items():
        chunks.extend(chunk_document(doc_id, text, size, overlap))
    return chunks
