"""Re-indexing should be equivalent to building the final corpus once."""

import pytest

from codomyrmex.search import Document
from codomyrmex.search.hybrid import BM25Index as HybridBM25
from codomyrmex.search.semantic import BM25Index as SemanticBM25


def test_semantic_reindex_removes_previous_terms_and_restores_scores():
    updated, fresh = SemanticBM25(), SemanticBM25()
    page = Document(id="page", content="stale shared " * 10)
    updated.index(page)
    page.content = "fresh shared"
    for index in (updated, fresh):
        index.index(Document(id="other", content="shared shared"))
        index.index(page)
    assert updated.search("stale") == []
    for query in ("shared", "fresh"):
        results = {r.document.id: r.score for r in updated.search(query)}
        assert results == pytest.approx(
            {r.document.id: r.score for r in fresh.search(query)}
        )


def test_hybrid_reindex_counts_distinct_documents_only():
    updated, fresh = HybridBM25(), HybridBM25()
    updated.add_document("page", "stale shared " * 10)
    updated.add_document("page", "")
    for index in (updated, fresh):
        index.add_document("other", "stale shared shared")
        index.add_document("page", "fresh shared")
    for query in ("stale", "shared", "fresh"):
        assert dict(updated.search(query)) == pytest.approx(dict(fresh.search(query)))


def test_empty_replacements_retire_every_posting_and_allow_reindexing():
    semantic = SemanticBM25()
    hybrid = HybridBM25()
    for content in ("retired shared", ""):
        for key in ("a", "b"):
            semantic.index(Document(id=key, content=content))
            hybrid.add_document(key, content)
    assert semantic.search("retired shared") == []
    assert hybrid.search("retired shared") == []
    semantic.index(Document(id="a", content="fresh shared"))
    hybrid.add_document("a", "fresh shared")
    assert [r.document.id for r in semantic.search("shared")] == ["a"]
    assert [key for key, _ in hybrid.search("shared")] == ["a"]
    assert semantic.search("retired") == hybrid.search("retired") == []
