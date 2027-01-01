"""Chunk progress, size and source offsets across separator levels."""

import pytest

from codomyrmex.documents.chunking import ChunkConfig, ChunkStrategy, DocumentChunker


@pytest.mark.parametrize(("size", "overlap"), [(4, 4), (4, 5), (4, -1), (0, 0)])
def test_invalid_fixed_window_is_rejected(size, overlap):
    with pytest.raises(ValueError, match="chunk_"):
        DocumentChunker(
            ChunkConfig(
                strategy=ChunkStrategy.FIXED_SIZE,
                chunk_size=size,
                chunk_overlap=overlap,
            )
        ).chunk("")


def test_zero_recursive_size_is_rejected():
    with pytest.raises(ValueError, match="chunk_size"):
        DocumentChunker(ChunkConfig(chunk_size=0)).chunk("text")


def test_short_semantic_fallback_needs_no_overlap():
    config = ChunkConfig(strategy=ChunkStrategy.SEMANTIC, chunk_size=5)
    chunker = DocumentChunker(config)
    assert [chunk.text for chunk in chunker.chunk("short")] == ["short"]


def test_largest_valid_overlap_advances_one_character():
    config = ChunkConfig(
        strategy=ChunkStrategy.FIXED_SIZE,
        chunk_size=4,
        chunk_overlap=3,
        min_chunk_size=1,
    )
    chunks = DocumentChunker(config).chunk("abcdef")
    assert [chunk.text for chunk in chunks] == ["abcd", "bcde", "cdef"]


@pytest.mark.parametrize(
    "text",
    [
        "a" * 150,
        "a" * 180 + "\n\n" + "b" * 30,
        "a" * 30 + "\n\n" + "b" * 180,
        "lead\n\n" + "same line. " * 30 + "\nend",
        "abc\n\n" + "x" * 102 + "\n\n" + "x" * 102,
    ],
)
def test_recursive_chunks_have_exact_source_ranges(text):
    config = ChunkConfig(chunk_size=100, min_chunk_size=1)
    chunks = DocumentChunker(config).chunk(text, {"source": "book"})
    previous_end = 0
    for index, chunk in enumerate(chunks):
        assert chunk.index == index
        assert chunk.metadata == {"source": "book"}
        assert 0 < len(chunk.text) <= config.chunk_size
        assert previous_end <= chunk.start_char < chunk.end_char <= len(text)
        assert text[chunk.start_char : chunk.end_char] == chunk.text
        assert text[previous_end : chunk.start_char] in [*config.separators, ""]
        previous_end = chunk.end_char
    assert previous_end == len(text)


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (128, "a" * 80 + " " + "b" * 80),
        (1000, "a" * 950 + " " + "b" * 80),
        (128, "a" * 126 + "\n\nmid\n\n" + "b" * 126),
        (32, "a" * 75 + "\n" + "b" * 5),
    ],
)
def test_recursive_default_minimum_never_discards_content(size, text):
    chunks = DocumentChunker(ChunkConfig(chunk_size=size)).chunk(text)
    end = 0
    for index, chunk in enumerate(chunks):
        assert chunk.index == index
        assert 0 < len(chunk.text) <= size
        assert end <= chunk.start_char < chunk.end_char <= len(text)
        assert not text[end : chunk.start_char].strip()
        assert chunk.text == text[chunk.start_char : chunk.end_char]
        end = chunk.end_char
    assert end == len(text)


def test_short_tail_can_join_the_next_paragraph_when_they_fit():
    text = "x" * 110 + "\n\nlast"
    chunks = DocumentChunker(ChunkConfig(chunk_size=100)).chunk(text)
    assert [chunk.text for chunk in chunks] == ["x" * 100, "x" * 10 + "\n\nlast"]
    assert chunks[-1].start_char == 100
    assert chunks[-1].end_char == len(text)


@pytest.mark.parametrize("size", [3, 5, 6, 9])
def test_recursive_sentence_boundaries_preserve_punctuation(size):
    text = "First. Next. Last."
    chunks = DocumentChunker(ChunkConfig(chunk_size=size, min_chunk_size=1)).chunk(text)
    end = 0
    for chunk in chunks:
        assert 0 < chunk.char_count <= size
        assert chunk.text == text[chunk.start_char : chunk.end_char]
        assert not text[end : chunk.start_char].strip()
        end = chunk.end_char
    assert end == len(text)
    assert sum(chunk.text.count(".") for chunk in chunks) == 3
