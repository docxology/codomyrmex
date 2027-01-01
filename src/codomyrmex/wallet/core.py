"""Wallet Core Module.

Provides self-custody wallet management securely extending key management.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path

from codomyrmex.encryption.keys.key_manager import KeyManager
from codomyrmex.logging_monitoring import get_logger

from ._registration import Registration
from .exceptions import WalletError, WalletKeyError, WalletNotFoundError

logger = get_logger(__name__)


class WalletManager:
    """Manages secure self-custody wallets.

    Provides wallet creation, message signing, key rotation, and backup
    operations. Keys are stored via the encryption module's KeyManager
    and never exposed in plaintext.

    Attributes:
        key_manager: KeyManager instance for secure key storage.
    """

    def __init__(self, storage_path: Path | None = None):
        """Initialize WalletManager.

        Args:
            storage_path: Directory for keys and wallet metadata. Defaults to the KeyManager store.
        """
        self.key_manager = KeyManager(key_dir=storage_path)
        self._legacy: dict[str, tuple[str, str]] = {}
        self._recover_interrupted()

    def _registration(self, user_id: str) -> Registration:
        # Use the store's ID validation before constructing any sibling paths.
        return Registration(self.key_manager._key_filename(f"wallet_{user_id}_private"))

    def _recover_interrupted(self) -> None:
        """Finish interrupted publications, including deletion with no active key."""
        root = self.key_manager.key_dir
        for suffix in (".wallet.pending", ".wallet.previous"):
            for path in root.glob(f"wallet_*_private{suffix}"):
                user_id = path.name.removeprefix("wallet_").removesuffix(
                    f"_private{suffix}"
                )
                with self._registration(user_id).locked():
                    pass  # Entering the lock performs recovery.

    def _read(self, user_id: str, files: Registration) -> tuple[str, str] | None:
        if not files.key.exists() or files.metadata.exists():
            self._legacy.pop(user_id, None)
            return files.read()
        return self._legacy.get(user_id)

    def _require(self, user_id: str, files: Registration) -> tuple[str, str]:
        registration = self._read(user_id, files)
        if registration is None:
            raise WalletNotFoundError(user_id)
        return registration

    def _store_wallet(self, user_id: str, files: Registration, *, rotate: bool) -> str:
        """Publish a complete registration under its existing lock."""
        address = f"0x{uuid.uuid4().hex}"
        try:
            with files.publish(address, rotate=rotate):
                if not self.key_manager.store_key(
                    files.key.stem, secrets.token_bytes(32), overwrite=rotate
                ):
                    raise WalletKeyError(
                        f"Failed to store wallet key for user {user_id}"
                    )
        except FileExistsError as exc:
            raise WalletError(f"User {user_id} already has a wallet") from exc
        except OSError as exc:
            raise WalletKeyError(f"Failed to store wallet for user {user_id}") from exc
        self._legacy.pop(user_id, None)
        return address

    def create_wallet(self, user_id: str) -> str:
        """Create a new wallet for the user.

        Generates a wallet ID and securely stores a private key.

        Args:
            user_id: Unique identifier for the wallet owner.

        Returns:
            The generated wallet address (0x-prefixed hex string).

        Raises:
            WalletKeyError: If key storage fails.
            WalletError: If user already has a wallet.
        """
        files = self._registration(user_id)
        with files.locked():
            if files.key.exists() or files.metadata.exists():
                raise WalletError(f"User {user_id} already has a wallet")
            wallet_id = self._store_wallet(user_id, files, rotate=False)
        logger.info("Created wallet %s for user %s", wallet_id, user_id)
        return wallet_id

    def get_wallet_address(self, user_id: str) -> str | None:
        """Retrieve wallet address for a user.

        Args:
            user_id: The user identifier.

        Returns:
            Wallet address if found, None otherwise.
        """
        files = self._registration(user_id)
        if user_id not in self._legacy and not files.metadata.exists():
            # A lookup of a previously unseen name must not leave a lock file.
            return None
        with files.locked():
            registration = self._read(user_id, files)
            return registration[0] if registration is not None else None

    def has_wallet(self, user_id: str) -> bool:
        """Check if a user has a wallet.

        Args:
            user_id: The user identifier.

        Returns:
            True if user has a wallet.
        """
        return self.get_wallet_address(user_id) is not None

    def sign_message(self, user_id: str, message: bytes) -> bytes:
        """Sign a message with the user's private key.

        Uses HMAC-SHA256 for message authentication.

        Args:
            user_id: The user identifier.
            message: The message bytes to sign.

        Returns:
            The HMAC-SHA256 signature bytes.

        Raises:
            WalletNotFoundError: If user has no wallet or key is missing.
        """
        files = self._registration(user_id)
        with files.locked():
            self._require(user_id, files)
            key = self.key_manager.get_key(files.key.stem)
        if not key:
            raise WalletNotFoundError(f"Key missing for user {user_id}")

        return hmac.new(key, message, hashlib.sha256).digest()

    def verify_signature(self, user_id: str, message: bytes, signature: bytes) -> bool:
        """Verify a message signature.

        Args:
            user_id: The user identifier.
            message: The original message bytes.
            signature: The signature to verify.

        Returns:
            True if the signature is valid.

        Raises:
            WalletNotFoundError: If user has no wallet or key is missing.
        """
        expected = self.sign_message(user_id, message)
        return hmac.compare_digest(expected, signature)

    def rotate_keys(self, user_id: str, reason: str = "manual") -> str:
        """Rotate keys for the user and return new wallet ID.

        Replace the stored key and public registration as a recoverable update.

        Args:
            user_id: The user identifier.
            reason: Reason for rotation (for audit trail).

        Returns:
            New wallet address.

        Raises:
            WalletNotFoundError: If user has no wallet.
            WalletKeyError: If key storage fails.
        """
        files = self._registration(user_id)
        with files.locked():
            old_id, _ = self._require(user_id, files)
            new_wallet_id = self._store_wallet(user_id, files, rotate=True)
        logger.info(
            "Rotated keys for user %s: %s -> %s (%s)",
            user_id,
            old_id,
            new_wallet_id,
            reason,
        )
        return new_wallet_id

    def backup_wallet(self, user_id: str) -> dict:
        """Return backup metadata for a user's wallet.

        The backup contains metadata and a key hash only - never raw keys.

        Args:
            user_id: The user identifier.

        Returns:
            Backup metadata dict with user_id, wallet_id, key_hash, timestamp.

        Raises:
            WalletNotFoundError: If user has no wallet.
        """
        files = self._registration(user_id)
        with files.locked():
            address, created_at = self._require(user_id, files)
            key = self.key_manager.get_key(files.key.stem)

        return {
            "user_id": user_id,
            "wallet_id": address,
            "key_hash": hashlib.sha256(key).hexdigest() if key else None,
            "created_at": created_at,
            "backup_ts": datetime.now(UTC).isoformat(),
        }

    def delete_wallet(self, user_id: str) -> bool:
        """Delete a user's wallet and associated key.

        Args:
            user_id: The user identifier.

        Returns:
            True if deletion succeeded.

        Raises:
            WalletNotFoundError: If user has no wallet.
        """
        files = self._registration(user_id)
        with files.locked():
            self._require(user_id, files)
            with files.deleting():
                if not self.key_manager.delete_key(files.key.stem):
                    raise WalletNotFoundError(user_id)
            self._legacy.pop(user_id, None)
        logger.info("Deleted wallet for user %s", user_id)
        return True

    def list_wallets(self) -> dict[str, str]:
        """list all registered wallets.

        Returns:
            Dictionary mapping user_id to wallet_address.
        """
        self._recover_interrupted()
        root = self.key_manager.key_dir
        users = set(self._legacy)
        users.update(
            path.name.removeprefix("wallet_").removesuffix("_private.wallet.json")
            for path in root.glob("wallet_*_private.wallet.json")
            if not path.is_symlink() and path.is_file()
        )
        wallets = {}
        for user_id in sorted(users):
            try:
                address = self.get_wallet_address(user_id)
            except (ValueError, WalletKeyError):
                logger.warning("Skipping invalid registration for %s", user_id)
                continue
            if address is not None:
                wallets[user_id] = address
        return wallets

    def register_wallet(self, user_id: str, wallet_address: str) -> bool:
        """Register an existing wallet without creating a new key.

        This can restore a legacy key without saved public metadata
        when the original wallet address is known. Legacy registrations
        last for this manager instance only. Stored addresses take precedence.

        Args:
            user_id: The user identifier.
            wallet_address: The wallet address to register.

        Returns:
            True if the key exists on disk and registration succeeded.
        """
        files = self._registration(user_id)
        with files.locked():
            if not files.key.exists():
                return False
            if files.metadata.exists():
                stored = files.read()
                return stored is not None and stored[0] == wallet_address
            self._legacy[user_id] = wallet_address, datetime.now(UTC).isoformat()
            return True
