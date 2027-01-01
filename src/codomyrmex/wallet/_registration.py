"""Serialize publication of a registration and its existing key-file interface."""

from __future__ import annotations

import json
import os
import re
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from codomyrmex.logging_monitoring import get_logger

from .exceptions import WalletKeyError

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

logger = get_logger(__name__)


def _regular_file(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise WalletKeyError("Expected a regular registration file")


class Registration:
    """One registration under a trusted root, with a stable per-registration lock."""

    def __init__(self, key: Path) -> None:
        self.key = key
        self.metadata = key.with_suffix(".wallet.json")
        self.pending = key.with_suffix(".wallet.pending")
        self.previous = key.with_suffix(".wallet.previous")
        self._lock = key.with_suffix(".wallet.lock")

    @contextmanager
    def locked(self) -> Generator[None, None, None]:
        """Serialize cooperating readers and writers, including other processes."""
        _regular_file(self._lock)
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        # Never unlink the lock. A waiter may already have this inode open.
        with os.fdopen(os.open(self._lock, flags, 0o600), "r+b") as lock:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            # Closing the descriptor releases the lock on both platforms.
            for path in (self.key, self.metadata, self.pending, self.previous):
                _regular_file(path)
            self._recover()
            yield

    def _recover(self) -> None:
        """Resolve the previous writer's state before returning any public ID."""
        if self.previous.exists():
            # Rotation commits by renaming pending metadata. Deletion commits
            # by removing the metadata after unlinking the active file.
            if self.pending.exists() or (
                not self.key.exists() and self.metadata.exists()
            ):
                self.previous.replace(self.key)
            # Replacing two names for one inode may be a no-op.
            self.previous.unlink(missing_ok=True)
        if self.pending.exists():
            # Creation reserves an exclusive link to the staged metadata.
            # Only remove that exact reservation if no key was published.
            if (
                not self.key.exists()
                and self.metadata.exists()
                and self.pending.samefile(self.metadata)
            ):
                self.metadata.unlink()
            self.pending.unlink()

    def read(self) -> tuple[str, str] | None:
        """Read validated public metadata while the registration is locked."""
        if not self.key.is_file() or not self.metadata.is_file():
            return None
        try:
            if self.metadata.stat().st_size > 1024:
                raise ValueError("Oversized wallet metadata")
            data = json.loads(self.metadata.read_text(encoding="utf-8"))
            address, created_at = data["address"], data["created_at"]
            datetime.fromisoformat(created_at)
            if not re.fullmatch(r"0x[0-9a-f]{32}", address):
                raise ValueError("Invalid stored wallet address")
        except (OSError, KeyError, TypeError, ValueError):
            logger.warning("Skipping invalid wallet metadata for %s", self.key.stem)
            return None
        return address, created_at

    @contextmanager
    def publish(self, address: str, *, rotate: bool) -> Generator[None, None, None]:
        """Protect the prior generation until the new registration commits."""
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
            with os.fdopen(
                os.open(self.pending, flags, 0o600), "w", encoding="utf-8"
            ) as stream:
                json.dump(
                    {"address": address, "created_at": datetime.now(UTC).isoformat()},
                    stream,
                )
            if rotate:
                self.previous.hardlink_to(self.key)
            else:
                self.metadata.hardlink_to(self.pending)
            try:
                yield
            except FileExistsError:
                # A separate key-file user may have won exclusive creation.
                if not rotate and self.pending.samefile(self.metadata):
                    self.metadata.unlink()
                raise
            if rotate:
                self.pending.replace(self.metadata)
        except BaseException:
            self._recover()
            raise
        self._finish()

    @contextmanager
    def deleting(self) -> Generator[None, None, None]:
        """Keep a recoverable link until deletion of the public record commits."""
        if self.metadata.exists():
            self.previous.hardlink_to(self.key)
        try:
            yield
            self.metadata.unlink(missing_ok=True)
        except BaseException:
            self._recover()
            raise
        self._finish()

    def _finish(self) -> None:
        """A cleanup error after commit must not report a failed rotation."""
        try:
            self.previous.unlink(missing_ok=True)
            self.pending.unlink(missing_ok=True)
        except OSError:
            logger.warning("Registration cleanup deferred until next access")
