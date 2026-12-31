"""Tests for vector_store.persistent module."""

import json
import os
import stat

import pytest

try:
    from codomyrmex.vector_store import (
        InMemoryVectorStore,
        SearchResult,
    )
    from codomyrmex.vector_store.persistent import (
        CachedVectorStore,
        PersistentVectorStore,
    )

    HAS_MODULE = True
except ImportError:
    HAS_MODULE = False

if not HAS_MODULE:
    pytest.skip("vector_store.persistent module not available", allow_module_level=True)


def test_repeated_cached_add_retains_latest_backend_value():
    backend = InMemoryVectorStore()
    store = CachedVectorStore(backend=backend, cache_size=2)
    store.add("first", [1.0, 0.0], {"revision": 1})
    store.add("second", [0.0, 1.0])
    store.add("first", [0.5, 0.5], {"revision": 2})
    store.add("third", [1.0, 1.0])
    entry = store.get("first")
    assert entry is not None
    assert entry.embedding == [0.5, 0.5]
    assert entry.metadata == {"revision": 2}
    assert store.count() == 3
    assert store.cache_stats()["cache_size"] == 2


def test_cached_store_delete_and_clear_after_eviction():
    backend = InMemoryVectorStore()
    store = CachedVectorStore(backend=backend, cache_size=1)
    store.add("first", [1.0, 0.0])
    store.add("second", [0.0, 1.0])
    assert store.delete("first") is True
    assert store.get("first") is None
    assert store.get("second") is not None
    store.clear()
    assert store.count() == 0
    assert store.cache_stats()["cache_size"] == 0
    assert store.get("second") is None
    store.add("third", [0.5, 0.5])
    assert store.get("third") is not None


# ---------------------------------------------------------------------------
# PersistentVectorStore
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestPersistentVectorStore:
    """Test suite for PersistentVectorStore."""

    def test_create(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        assert store.count() == 0

    def test_add_and_get(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        store.add("v1", [1.0, 0.0, 0.0], {"label": "test"})
        entry = store.get("v1")
        assert entry is not None
        assert entry.id == "v1"
        assert entry.embedding == [1.0, 0.0, 0.0]
        assert entry.metadata["label"] == "test"

    def test_get_nonexistent(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        assert store.get("nonexistent") is None

    def test_delete(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        store.add("v1", [1.0, 0.0])
        assert store.delete("v1") is True
        assert store.get("v1") is None
        assert store.count() == 0

    def test_delete_nonexistent(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        assert store.delete("nonexistent") is False

    def test_count(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        assert store.count() == 2

    def test_clear(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        store.clear()
        assert store.count() == 0

    def test_search_cosine(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path, distance_metric="cosine")
        store.add("v1", [1.0, 0.0, 0.0])
        store.add("v2", [0.0, 1.0, 0.0])
        store.add("v3", [1.0, 0.1, 0.0])

        results = store.search([1.0, 0.0, 0.0], k=2)
        assert len(results) == 2
        assert all(isinstance(r, SearchResult) for r in results)
        # v1 should be most similar (identical vector)
        assert results[0].id == "v1"

    def test_search_euclidean(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path, distance_metric="euclidean")
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        results = store.search([1.0, 0.0], k=2)
        assert len(results) == 2
        # Euclidean: lower is better, so v1 should be first
        assert results[0].id == "v1"

    def test_search_dot_product(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path, distance_metric="dot_product")
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        results = store.search([1.0, 0.0])
        assert len(results) >= 1

    def test_invalid_distance_metric(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        with pytest.raises(ValueError, match="Unknown distance metric"):
            PersistentVectorStore(path=path, distance_metric="invalid")

    def test_search_with_filter(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        store.add("v1", [1.0, 0.0], {"category": "a"})
        store.add("v2", [0.9, 0.1], {"category": "b"})
        results = store.search(
            [1.0, 0.0],
            filter_fn=lambda m: m.get("category") == "a",
        )
        assert len(results) == 1
        assert results[0].id == "v1"

    def test_flush_saves_to_disk(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path, auto_save=False)
        store.add("v1", [1.0, 0.0])
        store.flush()
        assert os.path.exists(path)
        with open(path) as f:
            data = json.load(f)
        assert len(data["vectors"]) == 1

    def test_compact(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store = PersistentVectorStore(path=path)
        store.add("v1", [1.0, 0.0])
        store.compact()  # Should not raise
        assert os.path.exists(path)

    def test_persistence_across_instances(self, tmp_path):
        path = str(tmp_path / "vectors.json")
        store1 = PersistentVectorStore(path=path, auto_save=False)
        store1.add("v1", [1.0, 0.0], {"name": "first"})
        store1.flush()

        store2 = PersistentVectorStore(path=path)
        entry = store2.get("v1")
        assert entry is not None
        assert entry.metadata["name"] == "first"

    def test_load_nonexistent_file(self, tmp_path):
        path = str(tmp_path / "nonexistent.json")
        store = PersistentVectorStore(path=path)
        assert store.count() == 0

    @pytest.mark.parametrize(
        "content",
        [
            "not valid json {{{",
            "{}",
            '{"vectors": {}}',
            '{"vectors": [{"id":"v","embedding":null}]}',
            '{"vectors": [{"id":"v","embedding":["bad"]}]}',
            '{"vectors": [{"id":"v","embedding":[NaN]}]}',
            '{"vectors": [{"id":"v","embedding":[1],"metadata":[]}]}',
            '{"vectors": [{"id":"ok","embedding":[1]}, {"id":"incomplete"}]}',
            '{"vectors": [{"id":"v","embedding":[1]}, {"id":"v","embedding":[2]}]}',
            '{"vectors":[{"id":"kept","embedding":[1]}],"vectors":[]}',
            '{"vectors":[{"id":"kept","id":"other","embedding":[1]}]}',
            '{"vectors":[{"id":"v","embedding":[1],"metadata":{"a":1,"a":2}}]}',
        ],
    )
    def test_load_corrupt_file(self, tmp_path, content):
        path = tmp_path / "corrupt.json"
        path.write_text(content, encoding="utf-8")
        with pytest.raises(ValueError, match="vector store"):
            PersistentVectorStore(path=str(path))
        assert path.read_bytes() == content.encode()

    @pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity", "1e999"])
    def test_nonfinite_nested_metadata_is_rejected_before_rewrite(
        self, tmp_path, number
    ):
        path = tmp_path / "vectors.json"
        original = (
            '{"vectors":[{"id":"v","embedding":[1],"metadata":{"nested":['
            + number
            + "]}}]}"
        ).encode()
        path.write_bytes(original)
        with pytest.raises(ValueError, match="vector store"):
            PersistentVectorStore(str(path))
        assert path.read_bytes() == original

    @pytest.mark.skipif(
        not hasattr(os, "chflags") or not hasattr(stat, "UF_IMMUTABLE"),
        reason="requires filesystem support for user immutable files",
    )
    def test_failed_replace_removes_serialized_temp_and_permits_retry(self, tmp_path):
        path = tmp_path / "vectors.json"
        store = PersistentVectorStore(str(path), save_interval=1)
        store.add("kept", [1.0])
        original = path.read_bytes()
        flags = path.stat().st_flags
        # The directory stays writable, so staging succeeds and replace fails.
        try:
            os.chflags(path, flags | stat.UF_IMMUTABLE)
        except OSError as exc:
            pytest.skip(f"Immutable flag unavailable on this filesystem: {exc}")
        try:
            with pytest.raises(PermissionError):
                store.add("next", [2.0])
            assert store.get("next") is None
            assert path.read_bytes() == original
            assert list(tmp_path.iterdir()) == [path]
        finally:
            os.chflags(path, flags)
        store.add("next", [2.0])
        assert PersistentVectorStore(str(path)).count() == 2

    def test_failed_save_preserves_previous_snapshot(self, tmp_path):
        path = tmp_path / "vectors.json"
        store = PersistentVectorStore(path=str(path), save_interval=1)
        store.add("good", [1.0], {"revision": 1})
        path.chmod(0o640)
        mode = stat.S_IMODE(path.stat().st_mode)
        original = path.read_bytes()
        with pytest.raises(TypeError):
            store.add("bad", [2.0], {"unsupported": object()})
        assert path.read_bytes() == original
        assert list(tmp_path.iterdir()) == [path]
        restored = PersistentVectorStore(path=str(path))
        assert restored.count() == 1
        assert restored.get("good") is not None
        assert store.get("bad") is None
        original_entry = store.get("good")
        with pytest.raises(TypeError):
            store.add("good", [2.0], {"unsupported": object()})
        assert store.get("good") is original_entry
        store.add("next", [3.0])
        assert stat.S_IMODE(path.stat().st_mode) == mode
        reopened = PersistentVectorStore(path=str(path))
        assert reopened.count() == 2
        assert reopened.get("next") is not None
        kept = reopened.get("good")
        assert kept is not None
        assert kept.metadata == {"revision": 1}
        assert kept.embedding == [1.0]

    def test_buffered_autosave_recovers_before_and_at_the_interval(self, tmp_path):
        path = tmp_path / "vectors.json"
        store = PersistentVectorStore(str(path), save_interval=2)
        with pytest.raises(TypeError):
            store.add("bad", [0.0], {"value": object()})
        store.add("first", [1.0])
        assert not path.exists()
        with pytest.raises(TypeError):
            store.add("second", [2.0], {"value": object()})
        assert not path.exists()
        assert store.count() == 1
        store.add("second", [2.0])
        assert PersistentVectorStore(str(path)).count() == 2

    def test_flush_revalidates_mutable_entries_before_replacing_snapshot(
        self, tmp_path
    ):
        path = tmp_path / "vectors.json"
        store = PersistentVectorStore(str(path), auto_save=False)
        store.add("first", [1.0])
        store.flush()
        previous = path.read_bytes()
        entry = store.get("first")
        assert entry is not None
        entry.embedding[0] = float("inf")
        with pytest.raises(ValueError):
            store.flush()
        assert path.read_bytes() == previous
        entry.embedding[0] = 2.0
        store.flush()
        assert path.read_bytes() != previous

    def test_snapshot_link_is_neither_followed_nor_replaced(self, tmp_path):
        target = tmp_path / "target.json"
        target.write_bytes(b'{"vectors":[]}')
        path = tmp_path / "vectors.json"
        store = PersistentVectorStore(str(path), save_interval=1)
        store.add("kept", [1.0])
        path.unlink()
        path.symlink_to(target)
        with pytest.raises(ValueError, match="symlink"):
            PersistentVectorStore(str(path))
        with pytest.raises(ValueError, match="symlink"):
            store.delete("kept")
        with pytest.raises(ValueError, match="symlink"):
            store.clear()
        assert store.get("kept") is not None
        assert path.is_symlink()
        assert target.read_bytes() == b'{"vectors":[]}'
        path.unlink()
        store.flush()
        assert PersistentVectorStore(str(path)).get("kept") is not None


# ---------------------------------------------------------------------------
# CachedVectorStore
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCachedVectorStore:
    """Test suite for CachedVectorStore."""

    def _make_backend(self):
        return InMemoryVectorStore()

    def test_create(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend, cache_size=10)
        assert store._cache_size == 10

    def test_add_and_get(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        store.add("v1", [1.0, 0.0], {"label": "test"})
        entry = store.get("v1")
        assert entry is not None
        assert entry.id == "v1"

    def test_get_from_cache(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        store.add("v1", [1.0, 0.0])
        # First get populates cache
        store.get("v1")
        # Second get should hit cache
        entry = store.get("v1")
        assert entry is not None
        assert entry.id == "v1"

    def test_get_nonexistent(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        assert store.get("nonexistent") is None

    def test_delete(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        store.add("v1", [1.0, 0.0])
        store.get("v1")  # Populate cache
        result = store.delete("v1")
        assert result is True
        assert store.get("v1") is None

    def test_search_delegates_to_backend(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        results = store.search([1.0, 0.0])
        assert len(results) == 2

    def test_count(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        assert store.count() == 2

    def test_clear(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend)
        store.add("v1", [1.0, 0.0])
        store.get("v1")  # Populate cache
        store.clear()
        assert store.count() == 0
        assert len(store._cache) == 0

    def test_cache_eviction(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend, cache_size=2)
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        store.add("v3", [0.5, 0.5])
        store.get("v1")
        store.get("v2")
        store.get("v3")  # Should evict v1
        assert len(store._cache) == 2
        assert "v1" not in store._cache

    def test_cache_stats(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend, cache_size=100)
        store.add("v1", [1.0, 0.0])
        store.get("v1")
        stats = store.cache_stats()
        assert "cache_size" in stats
        assert "max_size" in stats
        assert stats["max_size"] == 100

    def test_cache_update_on_repeated_get(self):
        backend = self._make_backend()
        store = CachedVectorStore(backend=backend, cache_size=3)
        store.add("v1", [1.0, 0.0])
        store.add("v2", [0.0, 1.0])
        store.add("v3", [0.5, 0.5])
        store.get("v1")
        store.get("v2")
        store.get("v3")
        # Access v1 again to move it to end of LRU
        store.get("v1")
        # Now add v4, which should evict v2 (oldest)
        store.add("v4", [0.1, 0.9])
        store.get("v4")
        assert "v1" in store._cache
        assert "v2" not in store._cache
