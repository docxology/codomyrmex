"""API key management with expiry, rate limits, and rotation.

Provides:
- API key generation with configurable prefix and entropy
- Expiry-based automatic invalidation
- Per-key rate limits (requests per period)
- Key rotation (issue new key, revoke old)
- Key listing and search
"""

from __future__ import annotations

import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from threading import RLock

from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


@dataclass
class APIKey:
    """Metadata for an issued API key."""

    key: str
    user_id: str
    permissions: list[str]
    created_at: float = field(default_factory=time.time)
    expires_at: float | None = None  # None = no expiry
    rate_limit: int = 0  # 0 = unlimited
    label: str = ""
    revoked: bool = False
    request_count: int = 0

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return time.time() >= self.expires_at

    @property
    def is_valid(self) -> bool:
        return not self.revoked and not self.is_expired


class APIKeyManager:
    """Manager for API key generation, validation, and lifecycle.

    Example::

        mgr = APIKeyManager(prefix="myapp")
        key_str = mgr.generate("alice", permissions=["read", "write"], ttl_seconds=3600)
        info = mgr.validate(key_str)
        assert info is not None and info.user_id == "alice"
    """

    def __init__(self, prefix: str = "codomyrmex") -> None:
        self._prefix = prefix
        self._keys: dict[str, APIKey] = {}
        self._requests: dict[str, deque[float]] = {}
        self._lock = RLock()

    def generate(
        self,
        user_id: str,
        permissions: list[str] | None = None,
        ttl_seconds: float | None = None,
        rate_limit: int = 0,
        label: str = "",
    ) -> str:
        """Generate a new API key.

        Args:
            user_id: Owner of the key.
            permissions: Granted permissions (default: ["read"]).
            ttl_seconds: Time-to-live in seconds. None = no expiry.
            rate_limit: Max requests per minute. 0 = unlimited.
            label: Human-readable label for the key.

        Returns:
            The generated API key string.
        """
        key_str = f"{self._prefix}_{secrets.token_urlsafe(32)}"
        now = time.time()
        api_key = APIKey(
            key=key_str,
            user_id=user_id,
            permissions=permissions or ["read"],
            created_at=now,
            expires_at=(now + ttl_seconds) if ttl_seconds is not None else None,
            rate_limit=rate_limit,
            label=label,
        )
        with self._lock:
            self._keys[key_str] = api_key
        logger.info(
            "Generated API key for %s (label=%s, ttl=%s)", user_id, label, ttl_seconds
        )
        return key_str

    def validate(self, key_str: str) -> APIKey | None:
        """Validate an API key and return its metadata if valid.

        Returns None for invalid keys or a full rolling 60-second window.
        Only admitted requests increment the lifetime request count.
        """
        with self._lock:
            api_key = self._keys.get(key_str)
            if api_key is None or not api_key.is_valid:
                return None
            if api_key.rate_limit > 0:
                now = time.monotonic()
                requests = self._requests.setdefault(key_str, deque())
                while requests and requests[0] <= now - 60:
                    requests.popleft()
                if len(requests) >= api_key.rate_limit:
                    return None
                requests.append(now)
            api_key.request_count += 1
            return api_key

    def revoke(self, key_str: str) -> bool:
        """Revoke an API key."""
        with self._lock:
            api_key = self._keys.get(key_str)
            if api_key is None:
                return False
            api_key.revoked = True
            self._requests.pop(key_str, None)
            logger.info("Revoked API key for %s", api_key.user_id)
            return True

    def rotate(self, old_key_str: str, ttl_seconds: float | None = None) -> str | None:
        """Rotate an API key: revoke old, issue new with same permissions.

        Returns:
            New key string, or None if old key was invalid.
        """
        with self._lock:
            old = self._keys.get(old_key_str)
            if old is None or not old.is_valid:
                return None
            self.revoke(old_key_str)
            return self.generate(
                user_id=old.user_id,
                permissions=old.permissions,
                ttl_seconds=ttl_seconds,
                rate_limit=old.rate_limit,
                label=f"{old.label} (rotated)",
            )

    def list_keys(
        self, user_id: str | None = None, include_revoked: bool = False
    ) -> list[APIKey]:
        """list API keys, optionally filtered by user and status.

        Args:
            user_id: Filter to a specific user.
            include_revoked: Whether to include revoked keys.
        """
        with self._lock:
            keys = list(self._keys.values())
        if user_id:
            keys = [k for k in keys if k.user_id == user_id]
        if not include_revoked:
            keys = [k for k in keys if not k.revoked]
        return keys

    def cleanup_expired(self) -> int:
        """Remove expired and revoked keys from memory. Returns count removed."""
        with self._lock:
            to_remove = [k for k, v in self._keys.items() if not v.is_valid]
            for key in to_remove:
                del self._keys[key]
                self._requests.pop(key, None)
            return len(to_remove)

    @property
    def active_count(self) -> int:
        with self._lock:
            return sum(1 for k in self._keys.values() if k.is_valid)

    @property
    def total_count(self) -> int:
        return len(self._keys)
