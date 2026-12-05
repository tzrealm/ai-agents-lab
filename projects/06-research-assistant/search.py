"""A tiny offline search tool over the Markdown files in `corpus/`.

Scoring is plain TF-IDF over lowercase word tokens: enough to make the agent
loop realistic without any network access or extra dependencies.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

CORPUS_DIR = Path(__file__).parent / "corpus"

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from",
    "how", "in", "is", "it", "its", "of", "on", "or", "should", "so", "that", "the",
    "their", "this", "to", "use", "when", "what", "which", "with", "why",
}


def tokenize(text: str) -> list[str]:
    tokens = []
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in STOPWORDS or len(word) < 3:
            continue
        # Crude plural stripping so "subagents" matches "subagent".
        if word.endswith("s") and not word.endswith("ss") and len(word) > 4:
            word = word[:-1]
        tokens.append(word)
    return tokens


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    body: str


@dataclass(frozen=True)
class Hit:
    doc: Document
    score: float
    snippet: str


class SearchIndex:
    def __init__(self, docs: list[Document]) -> None:
        self.docs = sorted(docs, key=lambda d: d.doc_id)
        self._tf = {d.doc_id: Counter(tokenize(d.title + " " + d.body)) for d in self.docs}
        df: Counter[str] = Counter()
        for counts in self._tf.values():
            df.update(counts.keys())
        n = len(self.docs)
        self._idf = {term: math.log(1 + n / freq) for term, freq in df.items()}

    @classmethod
    def from_dir(cls, path: Path = CORPUS_DIR) -> "SearchIndex":
        docs = []
        for file in sorted(path.glob("*.md")):
            lines = file.read_text(encoding="utf-8").strip().splitlines()
            title = lines[0].lstrip("# ").strip()
            body = "\n".join(lines[1:]).strip()
            docs.append(Document(doc_id=file.stem, title=title, body=body))
        return cls(docs)

    def search(self, query: str, k: int = 3) -> list[Hit]:
        terms = tokenize(query)
        hits = []
        for doc in self.docs:
            tf = self._tf[doc.doc_id]
            score = sum(tf[t] * self._idf.get(t, 0.0) for t in terms)
            if score > 0:
                hits.append(Hit(doc, round(score, 3), self._best_paragraph(doc, terms)))
        hits.sort(key=lambda h: (-h.score, h.doc.doc_id))
        return hits[:k]

    @staticmethod
    def _best_paragraph(doc: Document, terms: list[str]) -> str:
        paragraphs = [p.strip() for p in doc.body.split("\n\n") if p.strip()]
        return max(paragraphs, key=lambda p: sum(1 for t in tokenize(p) if t in terms))


# #region tool
SEARCH_TOOL = {
    "name": "search_corpus",
    "description": (
        "Keyword search over a small offline corpus of notes about agent design. "
        "Returns up to k results as lines of the form '[doc-id] Title: snippet'. "
        "Cite results by their [doc-id]."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Keywords to search for"},
            "k": {"type": "integer", "description": "Max results (1-5)", "default": 3},
        },
        "required": ["query"],
    },
}


def run_search_tool(index: SearchIndex, tool_input: dict) -> tuple[str, list[str]]:
    """Execute the tool. Returns (text for the model, doc ids found)."""
    query = str(tool_input.get("query", "")).strip()
    if not query:
        raise ValueError("query must be a non-empty string")
    k = max(1, min(int(tool_input.get("k", 3)), 5))
    hits = index.search(query, k)
    if not hits:
        return "No results.", []
    lines = [f"[{h.doc.doc_id}] {h.doc.title}: {h.snippet}" for h in hits]
    return "\n".join(lines), [h.doc.doc_id for h in hits]
# #endregion tool
