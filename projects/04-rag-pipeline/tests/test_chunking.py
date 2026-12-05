import pytest

from chunking import chunk_document, chunk_words


def test_windows_overlap_and_cover_every_word() -> None:
    words = [f"w{i}" for i in range(10)]
    windows = chunk_words(words, size=4, overlap=1)
    assert windows == [(0, 4), (3, 7), (6, 10)]
    covered = {i for s, e in windows for i in range(s, e)}
    assert covered == set(range(10))


def test_last_window_may_be_short_and_no_empty_tail() -> None:
    assert chunk_words(list("abcdefg"), size=4, overlap=2) == [(0, 4), (2, 6), (4, 7)]
    assert chunk_words(list("abcd"), size=4, overlap=2) == [(0, 4)]
    assert chunk_words([], size=4, overlap=2) == []


@pytest.mark.parametrize("size,overlap", [(0, 0), (4, 4), (4, -1)])
def test_invalid_parameters_raise(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunk_words(list("abc"), size, overlap)


def test_chunk_document_ids_title_and_overlap_text() -> None:
    text = "# My Title\n\none two three four five six seven"
    chunks = chunk_document("doc", text, size=4, overlap=2)
    assert [c.id for c in chunks] == ["doc#0", "doc#1", "doc#2"]
    assert all(c.title == "My Title" for c in chunks)
    assert chunks[0].text == "one two three four"
    assert chunks[1].text == "three four five six"  # shares 2 words with chunk 0
    assert chunks[0].indexed_text.startswith("My Title\n")
