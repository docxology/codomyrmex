"""
Persistent Vector Store

File-backed vector storage for persistence across restarts.
"""

import json
import math
import os
import stat
import tempfile
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import (
    DistanceMetric,
    SearchResult,
    VectorEntry,
    VectorStore,
)
from ._search_mixin import _SearchMixin


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate members before JSON decoding discards earlier values."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key!r}")
        result[key] = value
    return result


def _finite_number(token: str) -> float:
    """Reject nonfinite JSON constants and overflowing exponents at any depth."""
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON number")
    return value


def _validate_entry(entry: VectorEntry) -> None:
    """Keep the on-disk snapshot readable by the same store."""
    if not isinstance(entry.id, str) or not isinstance(entry.metadata, dict):
        raise ValueError("invalid vector ID or metadata")
    if not isinstance(entry.embedding, list) or not all(
        isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
        for x in entry.embedding
    ):
        raise ValueError("invalid vector embedding")


class PersistentVectorStore(_SearchMixin, VectorStore):
    """File-backed vectors. Invalid snapshots and symlink paths raise ValueError.

    A mutation that triggers an automatic save takes effect only after that
    save succeeds. Earlier buffered mutations are retained for a retry.
    """

    def __init__(
        self,
        path: str,
        distance_metric: str = "cosine",
        auto_save: bool = True,
        save_interval: int = 100,  # Save every N operations
    ):
        self._path = Path(path)
        self._auto_save = auto_save
        self._save_interval = save_interval
        self._operation_count = 0
        self._lock = threading.RLock()

        # set up distance function
        if distance_metric == "cosine":
            self._distance_fn = DistanceMetric.cosine
            self._higher_is_better = True
        elif distance_metric == "euclidean":
            self._distance_fn = DistanceMetric.euclidean
            self._higher_is_better = False
        elif distance_metric == "dot_product":
            self._distance_fn = DistanceMetric.dot_product
            self._higher_is_better = True
        else:
            raise ValueError(f"Unknown distance metric: {distance_metric}")

        self._distance_metric = distance_metric
        self._vectors: dict[str, VectorEntry] = {}

        # Load existing data
        self._load()

    def _snapshot_mode(self) -> int | None:
        """Check the final path component consistently on open and replace."""
        try:
            existing = self._path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(existing.st_mode):
            raise ValueError("Vector store path cannot be a symlink or special file")
        return stat.S_IMODE(existing.st_mode)

    def _load(self) -> None:
        """Validate the complete snapshot before replacing any in-memory state."""
        if self._snapshot_mode() is None:
            return
        vectors: dict[str, VectorEntry] = {}
        try:
            with self._path.open(encoding="utf-8") as f:
                data = json.load(
                    f,
                    object_pairs_hook=_unique_object,
                    parse_float=_finite_number,
                    parse_constant=_finite_number,
                )
            if not isinstance(data, dict) or not isinstance(data.get("vectors"), list):
                raise ValueError("expected a vectors list")
            for item in data["vectors"]:
                if not isinstance(item, dict):
                    raise ValueError("expected a vector object")
                entry = VectorEntry(
                    id=item["id"],
                    embedding=item["embedding"],
                    metadata=item.get("metadata", {}),
                )
                _validate_entry(entry)
                if entry.id in vectors:
                    raise ValueError("duplicate vector ID")
                vectors[entry.id] = entry
        except (ValueError, KeyError, OverflowError) as exc:
            raise ValueError(f"Invalid vector store {self._path}: {exc}") from exc
        self._vectors = vectors

    def _save(self, vectors: dict[str, VectorEntry]) -> None:
        """Save a complete snapshot to a regular file."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        mode = self._snapshot_mode()

        # A caller may have changed an entry returned by get() since add().
        for key, entry in vectors.items():
            _validate_entry(entry)
            if key != entry.id:
                raise ValueError("Stored vector ID has changed")
        data = {
            "distance_metric": self._distance_metric,
            "vectors": [
                {
                    "id": e.id,
                    "embedding": e.embedding,
                    "metadata": e.metadata,
                }
                for e in vectors.values()
            ],
        }

        pending: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self._path.parent, delete=False
            ) as temp:
                pending = Path(temp.name)
                json.dump(data, temp, allow_nan=False, sort_keys=True)
                temp.flush()
                os.fsync(temp.fileno())
            if mode is not None:
                pending.chmod(mode)
            pending.replace(self._path)
            pending = None
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)

    def _update(self, key: str, entry: VectorEntry | None) -> None:
        """Stage the change separately only on operations that write to disk."""
        saving = self._auto_save and self._operation_count + 1 >= self._save_interval
        vectors = self._vectors.copy() if saving else self._vectors
        if entry is None:
            del vectors[key]
        else:
            if self._auto_save and not saving:
                # Reject bad inputs on the operation that supplied them, not
                # on the next valid operation that reaches the save interval.
                _validate_entry(entry)
                if entry.metadata:
                    json.dumps(entry.metadata, allow_nan=False, sort_keys=True)
            vectors[key] = entry
        if saving:
            self._save(vectors)
            self._vectors = vectors
            self._operation_count = 0
        elif self._auto_save:
            self._operation_count += 1

    def add(
        self,
        id: str,
        embedding: list[float],
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add a vector."""
        with self._lock:
            self._update(
                id, VectorEntry(id=id, embedding=embedding, metadata=metadata or {})
            )

    def get(self, id: str) -> VectorEntry | None:
        """Get a vector by ID."""
        with self._lock:
            return self._vectors.get(id)

    def delete(self, id: str) -> bool:
        """Delete a vector."""
        with self._lock:
            if id in self._vectors:
                self._update(id, None)
                return True
        return False

    def count(self) -> int:
        """Get vector count."""
        with self._lock:
            return len(self._vectors)

    def clear(self) -> None:
        """Clear all vectors."""
        with self._lock:
            if self._auto_save:
                self._save({})
            self._vectors.clear()
            self._operation_count = 0

    def flush(self) -> None:
        """Force save to disk."""
        with self._lock:
            self._save(self._vectors)
            self._operation_count = 0

    def compact(self) -> None:
        """Compact storage (re-save to remove any fragmentation)."""
        self.flush()


class CachedVectorStore(VectorStore):
    """Vector store with LRU caching for frequently accessed vectors."""

    def __init__(
        self,
        backend: VectorStore,
        cache_size: int = 1000,
    ):
        self._backend = backend
        self._cache_size = cache_size
        self._cache: OrderedDict[str, VectorEntry] = OrderedDict()
        self._lock = threading.Lock()

    def _update_cache(self, entry: VectorEntry) -> None:
        """Update cache with LRU eviction."""
        if entry.id in self._cache:
            self._cache.move_to_end(entry.id)
        elif len(self._cache) >= self._cache_size:
            self._cache.popitem(last=False)

        self._cache[entry.id] = entry

    def add(
        self,
        id: str,
        embedding: list[float],
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Add a vector."""
        self._backend.add(id, embedding, metadata)
        entry = VectorEntry(id=id, embedding=embedding, metadata=metadata or {})
        with self._lock:
            self._update_cache(entry)

    def get(self, id: str) -> VectorEntry | None:
        """Get with cache."""
        with self._lock:
            if id in self._cache:
                self._cache.move_to_end(id)
                return self._cache[id]

        entry = self._backend.get(id)
        if entry:
            with self._lock:
                self._update_cache(entry)
        return entry

    def delete(self, id: str) -> bool:
        """Delete from backend and cache."""
        with self._lock:
            if id in self._cache:
                del self._cache[id]
        return self._backend.delete(id)

    def search(
        self,
        query: list[float],
        k: int = 10,
        filter_fn: Callable[[dict[str, Any]], bool] | None = None,
    ) -> list[SearchResult]:
        """Search (not cached)."""
        return self._backend.search(query, k, filter_fn)

    def count(self) -> int:
        """Count."""
        return self._backend.count()

    def clear(self) -> None:
        """Clear."""
        with self._lock:
            self._cache.clear()
        self._backend.clear()

    def cache_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        return {
            "cache_size": len(self._cache),
            "max_size": self._cache_size,
            "hit_rate": 0.0,  # Would track hits/misses
        }
