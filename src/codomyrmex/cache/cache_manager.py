"""Cache manager — multi-backend orchestration with namespacing and TTL defaults.

Provides:
- CacheManager: registry of named cache instances across backends
- Backend selection (in_memory, file_based, redis with auto-fallback)
- Default TTL configuration per cache
- list/remove/clear operations across all caches
- Summary statistics
"""

from __future__ import annotations

import hashlib
import math
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from codomyrmex.logging_monitoring import get_logger

from .backends.file_based import FileBasedCache
from .backends.in_memory import InMemoryCache

if TYPE_CHECKING:
    from .cache import Cache

logger = get_logger(__name__)


class CacheManager:
    """Manager for named cache instances across multiple backends.

    Example::

        mgr = CacheManager(default_ttl=300)
        cache = mgr.get_cache("sessions", backend="in_memory")
        cache.set("user_123", {"role": "admin"})
    """

    SUPPORTED_BACKENDS = ("in_memory", "file_based", "redis")

    def __init__(
        self,
        default_backend: str = "in_memory",
        default_ttl: float = 0,
        *,
        file_cache_dir: Path | None = None,
    ) -> None:
        self._caches: dict[str, Cache] = {}
        self._backends: dict[str, str] = {}  # cache_key -> backend name
        self._default_backend = default_backend
        self._default_ttl = default_ttl
        self._file_cache_dir = file_cache_dir
        self._created_at: dict[str, float] = {}

    def get_cache(self, name: str = "default", backend: str | None = None) -> Cache:
        """Get or create a cache instance by name.

        Args:
            name: Cache name.
            backend: Cache backend (in_memory, file_based, redis). Defaults to configured.

        Returns:
            Cache instance.
        """
        backend = backend or self._default_backend
        cache_key = f"{name}:{backend}"

        if cache_key not in self._caches:
            self._caches[cache_key] = self._create_backend(backend, name)
            self._backends[cache_key] = backend
            self._created_at[cache_key] = time.time()
            logger.info("Created cache '%s' with backend '%s'", name, backend)

        return self._caches[cache_key]

    def _create_backend(self, backend: str, name: str) -> Cache:
        """Apply TTL defaults and isolate named file caches beneath one root."""
        ttl = self._default_ttl or None
        if backend == "file_based":
            root = (
                self._file_cache_dir or Path(tempfile.gettempdir()) / "codomyrmex_cache"
            )
            # A cache name is an identifier, never a filesystem path.
            directory = root / hashlib.sha256(name.encode()).hexdigest()
            return FileBasedCache(cache_dir=directory, default_ttl=ttl)
        if backend == "redis":
            try:
                from .backends.redis_backend import RedisCache

                return RedisCache(default_ttl=math.ceil(ttl) if ttl else None)
            except (ImportError, TypeError, OSError):
                logger.warning("Redis not available, falling back to in-memory cache")
        elif backend != "in_memory":
            logger.warning("Unknown backend %s, using in-memory cache", backend)
        return InMemoryCache(default_ttl=ttl)

    def has_cache(self, name: str) -> bool:
        """Check if a named cache exists."""
        return any(k.startswith(f"{name}:") for k in self._caches)

    def remove_cache(self, name: str) -> bool:
        """Remove a named cache (all backends)."""
        keys_to_remove = [k for k in self._caches if k.startswith(f"{name}:")]
        for key in keys_to_remove:
            del self._caches[key]
            self._backends.pop(key, None)
            self._created_at.pop(key, None)
        return len(keys_to_remove) > 0

    def list_caches(self) -> list[dict[str, Any]]:
        """list all active caches with their metadata."""
        return [
            {
                "key": key,
                "backend": self._backends.get(key, "unknown"),
                "created_at": self._created_at.get(key, 0),
            }
            for key in sorted(self._caches.keys())
        ]

    def clear_all(self) -> int:
        """Clear all caches. Returns number of caches cleared."""
        count = len(self._caches)
        for cache in self._caches.values():
            if hasattr(cache, "clear"):
                cache.clear()
        return count

    @property
    def cache_count(self) -> int:
        """Return the number of managed cache instances."""
        return len(self._caches)

    @property
    def default_backend(self) -> str:
        """Return the default backend name for new caches."""
        return self._default_backend

    def summary(self) -> dict[str, Any]:
        """Summary of all managed caches."""
        backends_used = set(self._backends.values())
        return {
            "total_caches": self.cache_count,
            "backends_used": sorted(backends_used),
            "default_backend": self._default_backend,
            "default_ttl": self._default_ttl,
        }
