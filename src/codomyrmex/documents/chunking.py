"""Document chunking strategies for RAG pipelines.

Provides multiple chunking strategies (fixed-size, sentence-based,
semantic, recursive) for splitting documents into chunks suitable
for embedding and retrieval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ChunkStrategy(Enum):
    """Supported chunking strategies."""

    FIXED_SIZE = "fixed_size"
    SENTENCE = "sentence"
    PARAGRAPH = "paragraph"
    RECURSIVE = "recursive"
    SEMANTIC = "semantic"


@dataclass
class Chunk:
    """A document chunk with metadata."""

    text: str
    index: int
    start_char: int
    end_char: int
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def char_count(self) -> int:
        return len(self.text)

    @property
    def word_count(self) -> int:
        return len(self.text.split())


@dataclass
class ChunkConfig:
    """Configuration for chunking.

    Fixed-size windows require 0 <= chunk_overlap < chunk_size. Recursive
    splitting uses the ordered separators and falls back to hard character cuts.
    It treats min_chunk_size as a grouping preference, retaining shorter spans
    when combining them would exceed chunk_size. Separator whitespace can be
    omitted between chunks. Punctuation stays in the source spans.
    """

    strategy: ChunkStrategy = ChunkStrategy.RECURSIVE
    chunk_size: int = 1000
    chunk_overlap: int = 200
    min_chunk_size: int = 100
    separators: list[str] = field(default_factory=lambda: ["\n\n", "\n", ". ", " "])


class DocumentChunker:
    """Split documents into chunks for RAG pipelines.

    Supports multiple strategies with configurable overlap
    for context preservation across chunk boundaries.
    """

    def __init__(self, config: ChunkConfig | None = None) -> None:
        self._config = config or ChunkConfig()

    def chunk(self, text: str, metadata: dict[str, Any] | None = None) -> list[Chunk]:
        """Chunk text using the configured strategy."""
        if self._config.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        strategy = self._config.strategy
        if strategy == ChunkStrategy.FIXED_SIZE:
            return self._chunk_fixed(text, metadata)
        if strategy == ChunkStrategy.SENTENCE:
            return self._chunk_sentences(text, metadata)
        if strategy == ChunkStrategy.PARAGRAPH:
            return self._chunk_paragraphs(text, metadata)
        if strategy == ChunkStrategy.RECURSIVE:
            return self._chunk_recursive(text, self._config.separators, metadata)
        return self._chunk_fixed(text, metadata)

    def _chunk_fixed(self, text: str, metadata: dict[str, Any] | None) -> list[Chunk]:
        """Split text into fixed-size chunks with overlap."""
        chunks: list[Chunk] = []
        size = self._config.chunk_size
        overlap = self._config.chunk_overlap
        # A short semantic fallback has no overlapping windows.
        if self._config.strategy == ChunkStrategy.SEMANTIC and len(text) <= size:
            overlap = 0
        if not 0 <= overlap < size:
            raise ValueError("chunk_overlap must be >= 0 and less than chunk_size")

        for start in range(0, len(text), size - overlap):
            end = min(start + size, len(text))
            chunk_text = text[start:end]
            if len(chunk_text.strip()) >= self._config.min_chunk_size or start == 0:
                chunks.append(
                    Chunk(
                        text=chunk_text,
                        index=len(chunks),
                        start_char=start,
                        end_char=end,
                        metadata=metadata or {},
                    )
                )
            if end == len(text):
                break
        return chunks

    def _chunk_sentences(
        self, text: str, metadata: dict[str, Any] | None
    ) -> list[Chunk]:
        """Split text by sentences, grouping up to chunk_size."""
        sentences = re.split(r"(?<=[.!?])\s+", text)
        chunks: list[Chunk] = []
        current: list[str] = []
        current_len = 0
        char_pos = 0
        idx = 0
        for sentence in sentences:
            if current_len + len(sentence) > self._config.chunk_size and current:
                chunk_text = " ".join(current)
                chunks.append(
                    Chunk(
                        text=chunk_text,
                        index=idx,
                        start_char=char_pos - len(chunk_text),
                        end_char=char_pos,
                        metadata=metadata or {},
                    )
                )
                idx += 1
                # Keep overlap
                overlap_count = max(1, len(current) // 4)
                current = current[-overlap_count:]
                current_len = sum(len(s) for s in current)
            current.append(sentence)
            current_len += len(sentence)
            char_pos += len(sentence) + 1
        if current:
            chunk_text = " ".join(current)
            chunks.append(
                Chunk(
                    text=chunk_text,
                    index=idx,
                    start_char=max(0, char_pos - len(chunk_text)),
                    end_char=char_pos,
                    metadata=metadata or {},
                )
            )
        return chunks

    def _chunk_paragraphs(
        self, text: str, metadata: dict[str, Any] | None
    ) -> list[Chunk]:
        """Split text by paragraphs."""
        paragraphs = re.split(r"\n\s*\n", text)
        chunks: list[Chunk] = []
        char_pos = 0
        for idx, para in enumerate(paragraphs):
            para = para.strip()
            if len(para) >= self._config.min_chunk_size:
                chunks.append(
                    Chunk(
                        text=para,
                        index=idx,
                        start_char=char_pos,
                        end_char=char_pos + len(para),
                        metadata=metadata or {},
                    )
                )
            char_pos += len(para) + 2
        return chunks

    def _chunk_recursive(
        self, text: str, separators: list[str], metadata: dict[str, Any] | None
    ) -> list[Chunk]:
        """Recursively split text using separator hierarchy."""
        if len(text) <= self._config.chunk_size:
            return [
                Chunk(
                    text=text,
                    index=0,
                    start_char=0,
                    end_char=len(text),
                    metadata=metadata or {},
                )
            ]

        size = self._config.chunk_size
        chunks: list[Chunk] = []

        def split(start: int, end: int, depth: int) -> None:
            """Split a half-open span without losing its original offsets."""
            if start == end:
                return
            if end - start <= size or depth == len(separators) or not separators[depth]:
                for left in range(start, end, size):
                    right = min(left + size, end)
                    # A hard cut can leave a small tail before the next group.
                    # Rejoin it with its original separator only if both fit.
                    if (
                        chunks
                        and right - chunks[-1].start_char <= size
                        and min(chunks[-1].char_count, right - left)
                        < self._config.min_chunk_size
                    ):
                        previous = chunks[-1]
                        previous.end_char = right
                        previous.text = text[previous.start_char : right]
                        continue
                    chunks.append(
                        Chunk(
                            text=text[left:right],
                            index=len(chunks),
                            start_char=left,
                            end_char=right,
                            metadata=metadata or {},
                        )
                    )
                return

            sep = separators[depth]
            group_start = part_start = start
            for part in text[start:end].split(sep):
                part_end = part_start + len(part)
                if part_end - group_start > size and part_start > group_start:
                    # Retain punctuation such as the period in the default ". ".
                    boundary = part_start - len(sep) + len(sep.rstrip())
                    split(group_start, boundary, depth + 1)
                    group_start = part_start
                part_start = part_end + len(sep)
            split(group_start, end, depth + 1)

        split(0, len(text), 0)
        return chunks
