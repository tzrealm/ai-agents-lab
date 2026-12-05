"""Tokenization shared by the keyword (BM25) and vector (TF-IDF) retrievers."""

import re

# A deliberately tiny stopword list: enough to stop "the" and "is" from
# dominating scores, small enough to read at a glance.
STOPWORDS = frozenset(
    """a an and are as at be by can do does for from has have how in is it its
    of on or so that the their them then there these this to was what when where
    which who why will with""".split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase, split on non-alphanumerics, and drop stopwords."""
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]
