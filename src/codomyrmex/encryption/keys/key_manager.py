"""Key management for encryption keys."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from codomyrmex.logging_monitoring import get_logger

if TYPE_CHECKING:
    from collections.abc import Sequence

logger = get_logger(__name__)


class KeyManager:
    """Manager for encryption key storage and retrieval.

    Stores keys in individual files within a specified directory, with
    restrictive file permissions (0o600).
    """

    def __init__(self, key_dir: str | Path | None = None):
        """Initialize key manager.

        Args:
            key_dir: Directory for key storage. When omitted, uses the
                ``CODOMYRMEX_KEY_DIR`` environment variable if set and non-empty,
                otherwise falls back to ``~/.codomyrmex/keys``.
        """
        configured = os.environ.get("CODOMYRMEX_KEY_DIR", "").strip()
        if key_dir is not None or configured:
            self.key_dir = Path(key_dir if key_dir is not None else configured)
        else:
            self.key_dir = Path.home() / ".codomyrmex" / "keys"
            if self.key_dir.is_symlink():
                raise ValueError("Default key directory cannot be a symlink")
        self.key_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if key_dir is None and not configured and os.name == "posix":
            info = self.key_dir.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise PermissionError("Default key directory must be private")

    def _key_filename(self, key_id: str) -> Path:
        """Validate a single name without inspecting a possibly changing file."""
        if (
            not isinstance(key_id, str)
            or not key_id
            or key_id in {".", ".."}
            or any(char in key_id for char in "/\\:\x00")
        ):
            raise ValueError("Expected a nonempty key ID without path components")
        return self.key_dir / f"{key_id}.key"

    def _key_path(self, key_id: str) -> Path:
        """A key ID names one regular file within the selected store."""
        path = self._key_filename(key_id)
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Expected a regular key file")
        return path

    def store_key(self, key_id: str, key: bytes, *, overwrite: bool = True) -> bool:
        """Store an encryption key securely.

        Args:
            key_id: Unique key identifier.
            key: Key raw bytes to store.
            overwrite: When false, fail if the destination already exists.

        Returns:
            True if successful.

        Raises:
            IOError: If storage fails.
        """
        key_file = self._key_path(key_id)
        # Create privately in the same directory, then publish the complete file.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.key_dir, delete=False) as staged:
                temporary = Path(staged.name)
                staged.write(key)
            if overwrite:
                temporary.replace(key_file)
            else:
                os.link(temporary, key_file)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        logger.info("Stored key: %s", key_id)
        return True

    def get_key(self, key_id: str) -> bytes | None:
        """Retrieve a stored encryption key.

        Args:
            key_id: Unique key identifier.

        Returns:
            Stored key bytes if found, None otherwise.
        """
        try:
            key_file = self._key_path(key_id)
            if not key_file.exists():
                return None

            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            with os.fdopen(os.open(key_file, flags), "rb") as stream:
                return stream.read()
        except Exception as e:
            logger.error("Error retrieving key '%s': %s", key_id, e)
            raise

    def delete_key(self, key_id: str) -> bool:
        """Delete a stored encryption key.

        Args:
            key_id: Unique key identifier.

        Returns:
            True if deletion successful, False otherwise.
        """
        try:
            key_file = self._key_path(key_id)
            if key_file.exists():
                key_file.unlink()
                logger.info("Deleted key: %s", key_id)
                return True
            return False
        except Exception as e:
            logger.error("Error deleting key '%s': %s", key_id, e)
            raise

    def list_keys(self) -> Sequence[str]:
        """list all stored key identifiers.

        Returns:
            Sorted list of key ID strings.
        """
        return sorted(
            p.stem
            for p in self.key_dir.glob("*.key")
            if not p.is_symlink() and p.is_file() and p.suffix == ".key"
        )

    def key_exists(self, key_id: str) -> bool:
        """Check whether a key exists without loading it.

        Args:
            key_id: Unique key identifier.

        Returns:
            True if the key file exists.
        """
        return self._key_path(key_id).exists()

    def rotate_key(self, key_id: str, new_key: bytes) -> bytes | None:
        """Rotate a key: store a new key and return the old one.

        Args:
            key_id: Unique key identifier to rotate.
            new_key: Replacement key bytes.

        Returns:
            The previous key bytes, or None if no prior key existed.
        """
        old_key = self.get_key(key_id)
        self.store_key(key_id, new_key)
        return old_key
