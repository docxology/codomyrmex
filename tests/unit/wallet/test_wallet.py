"""Tests for the wallet module (recovery, key_rotation, exceptions, core)."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from codomyrmex.wallet.exceptions import (
    RitualError,
    WalletError,
    WalletKeyError,
    WalletNotFoundError,
)
from codomyrmex.wallet.security.key_rotation import (
    KeyRotation,
    RotationPolicy,
    RotationRecord,
)
from codomyrmex.wallet.security.recovery import (
    NaturalRitualRecovery,
    RitualStep,
    hash_response,
)


@pytest.mark.unit
class TestWalletExceptions:
    """Tests for wallet exception hierarchy."""

    def test_wallet_error_is_codomyrmex_error(self):
        from codomyrmex.exceptions import CodomyrmexError

        assert issubclass(WalletError, CodomyrmexError)

    def test_wallet_not_found_is_wallet_error(self):
        assert issubclass(WalletNotFoundError, WalletError)

    def test_wallet_key_error_is_wallet_error(self):
        assert issubclass(WalletKeyError, WalletError)

    def test_ritual_error_is_wallet_error(self):
        assert issubclass(RitualError, WalletError)

    def test_exception_message(self):
        err = WalletError("test message")
        assert "test message" in str(err)


@pytest.mark.unit
class TestHashResponse:
    """Tests for the hash_response function."""

    def test_hash_response(self):
        result = hash_response("my secret answer")
        expected = hashlib.sha256(b"my secret answer").hexdigest()
        assert result == expected

    def test_hash_response_deterministic(self):
        r1 = hash_response("same input")
        r2 = hash_response("same input")
        assert r1 == r2

    def test_hash_response_different_inputs(self):
        r1 = hash_response("input1")
        r2 = hash_response("input2")
        assert r1 != r2


@pytest.mark.unit
class TestRitualStep:
    """Tests for the RitualStep dataclass."""

    def test_ritual_step_creation(self):
        step = RitualStep(
            prompt="What is your pet's name?", expected_response_hash="abc123"
        )
        assert step.prompt == "What is your pet's name?"
        assert step.expected_response_hash == "abc123"


@pytest.mark.unit
class TestNaturalRitualRecovery:
    """Tests for the NaturalRitualRecovery class."""

    def setup_method(self):
        self.recovery = NaturalRitualRecovery()
        self.steps = [
            RitualStep(
                prompt="Pet name?", expected_response_hash=hash_response("fluffy")
            ),
            RitualStep(
                prompt="City born?", expected_response_hash=hash_response("portland")
            ),
        ]

    def test_init(self):
        assert self.recovery._rituals == {}
        assert self.recovery.max_attempts == 5

    def test_register_ritual(self):
        self.recovery.register_ritual("u1", self.steps)
        assert self.recovery.has_ritual("u1")

    def test_register_empty_raises(self):
        with pytest.raises(RitualError, match="at least one step"):
            self.recovery.register_ritual("u1", [])

    def test_get_prompts(self):
        self.recovery.register_ritual("u1", self.steps)
        prompts = self.recovery.get_prompts("u1")
        assert prompts == ["Pet name?", "City born?"]

    def test_get_prompts_no_ritual_raises(self):
        with pytest.raises(RitualError, match="No ritual defined"):
            self.recovery.get_prompts("unknown")

    def test_initiate_recovery_correct(self):
        self.recovery.register_ritual("u1", self.steps)
        result = self.recovery.initiate_recovery("u1", ["fluffy", "portland"])
        assert result is True

    def test_initiate_recovery_incorrect(self):
        self.recovery.register_ritual("u1", self.steps)
        result = self.recovery.initiate_recovery("u1", ["wrong", "portland"])
        assert result is False

    def test_initiate_recovery_wrong_step_count(self):
        self.recovery.register_ritual("u1", self.steps)
        result = self.recovery.initiate_recovery("u1", ["fluffy"])
        assert result is False

    def test_lockout_after_max_attempts(self):
        self.recovery.register_ritual("u1", self.steps)
        for _ in range(5):
            self.recovery.initiate_recovery("u1", ["wrong", "wrong"])
        with pytest.raises(RitualError, match="locked out"):
            self.recovery.initiate_recovery("u1", ["fluffy", "portland"])

    def test_remaining_attempts(self):
        self.recovery.register_ritual("u1", self.steps)
        assert self.recovery.get_remaining_attempts("u1") == 5
        self.recovery.initiate_recovery("u1", ["wrong", "wrong"])
        assert self.recovery.get_remaining_attempts("u1") == 4

    def test_success_resets_attempts(self):
        self.recovery.register_ritual("u1", self.steps)
        self.recovery.initiate_recovery("u1", ["wrong", "wrong"])
        self.recovery.initiate_recovery("u1", ["fluffy", "portland"])
        assert self.recovery.get_remaining_attempts("u1") == 5

    def test_unregister_ritual(self):
        self.recovery.register_ritual("u1", self.steps)
        result = self.recovery.unregister_ritual("u1")
        assert result is True
        assert not self.recovery.has_ritual("u1")

    def test_unregister_nonexistent(self):
        assert self.recovery.unregister_ritual("fake") is False

    def test_is_locked(self):
        self.recovery.register_ritual("u1", self.steps)
        assert self.recovery.is_locked("u1") is False

    def test_reset_attempts(self):
        self.recovery.register_ritual("u1", self.steps)
        for _ in range(5):
            self.recovery.initiate_recovery("u1", ["wrong", "wrong"])
        assert self.recovery.is_locked("u1") is True
        self.recovery.reset_attempts("u1")
        assert self.recovery.is_locked("u1") is False

    def test_max_attempts_setter(self):
        self.recovery.max_attempts = 3
        assert self.recovery.max_attempts == 3

    def test_max_attempts_setter_invalid(self):
        with pytest.raises(ValueError):
            self.recovery.max_attempts = 0


@pytest.mark.unit
class TestRotationPolicy:
    """Tests for the RotationPolicy dataclass."""

    def test_defaults(self):
        policy = RotationPolicy()
        assert policy.max_age_days == 90
        assert policy.max_signatures == 10000
        assert policy.auto_rotate is False

    def test_custom_values(self):
        policy = RotationPolicy(max_age_days=30, max_signatures=500, auto_rotate=True)
        assert policy.max_age_days == 30
        assert policy.max_signatures == 500
        assert policy.auto_rotate is True


@pytest.mark.unit
class TestRotationRecord:
    """Tests for the RotationRecord dataclass."""

    def test_creation(self):
        rec = RotationRecord(
            user_id="u1",
            old_wallet_id="0xaaa",
            new_wallet_id="0xbbb",
            timestamp="2024-01-01T00:00:00Z",
        )
        assert rec.user_id == "u1"
        assert rec.reason == "scheduled"

    def test_custom_reason(self):
        rec = RotationRecord(
            user_id="u1",
            old_wallet_id="0xaaa",
            new_wallet_id="0xbbb",
            timestamp="2024-01-01T00:00:00Z",
            reason="compromised",
        )
        assert rec.reason == "compromised"


@pytest.mark.unit
class TestKeyRotation:
    """Tests for the KeyRotation class."""

    def setup_method(self):
        self.kr = KeyRotation()

    def test_init_defaults(self):
        assert self.kr.policy.max_age_days == 90
        assert self.kr.policy.max_signatures == 10000

    def test_init_custom_policy(self):
        policy = RotationPolicy(max_age_days=7, max_signatures=100)
        kr = KeyRotation(policy=policy)
        assert kr.policy.max_age_days == 7

    def test_register_wallet(self):
        self.kr.register_wallet("u1", "0xabc")
        assert self.kr._signature_counts["u1"] == 0
        assert "u1" in self.kr._creation_times

    def test_record_signature(self):
        self.kr.register_wallet("u1", "0xabc")
        self.kr.record_signature("u1")
        assert self.kr._signature_counts["u1"] == 1

    def test_needs_rotation_by_signatures(self):
        policy = RotationPolicy(max_signatures=3)
        kr = KeyRotation(policy=policy)
        kr.register_wallet("u1", "0xabc")
        assert kr.needs_rotation("u1") is False
        for _ in range(3):
            kr.record_signature("u1")
        assert kr.needs_rotation("u1") is True

    def test_needs_rotation_no_wallet(self):
        assert self.kr.needs_rotation("unknown") is False

    def test_record_rotation(self):
        self.kr.register_wallet("u1", "0xold")
        self.kr.record_signature("u1")
        rec = self.kr.record_rotation("u1", "0xold", "0xnew", reason="manual")
        assert rec.user_id == "u1"
        assert rec.old_wallet_id == "0xold"
        assert rec.new_wallet_id == "0xnew"
        assert rec.reason == "manual"
        # Counter should be reset
        assert self.kr._signature_counts["u1"] == 0

    def test_get_rotation_history(self):
        self.kr.register_wallet("u1", "0xold")
        self.kr.record_rotation("u1", "0xold", "0xnew")
        history = self.kr.get_rotation_history("u1")
        assert len(history) == 1

    def test_get_rotation_history_no_user_raises(self):
        with pytest.raises(WalletNotFoundError):
            self.kr.get_rotation_history("unknown")

    def test_post_rotate_hook(self):
        hook_calls = []
        self.kr.add_post_rotate_hook(hook_calls.append)
        self.kr.register_wallet("u1", "0xold")
        self.kr.record_rotation("u1", "0xold", "0xnew")
        assert len(hook_calls) == 1

    def test_pre_hooks_observe_unmodified_state_and_isolate_failures(self):
        self.kr.register_wallet("u1", "original")
        self.kr.record_rotation("u1", "original", "old")
        self.kr.record_signature("u1")
        events = []

        def before(user_id, old_id):
            history = self.kr.get_rotation_history(user_id)
            events.append(
                (user_id, old_id, len(history), self.kr._signature_counts[user_id])
            )

        def fail(user_id, old_id):
            raise RuntimeError("observer failed")

        self.kr.add_pre_rotate_hook(fail)
        self.kr.add_pre_rotate_hook(before)
        self.kr.add_post_rotate_hook(events.append)
        record = self.kr.record_rotation("u1", "old", "new")
        assert events == [("u1", "old", 1, 1), record]
        assert self.kr._signature_counts["u1"] == 0
        assert self.kr.get_rotation_history("u1")[-1] == record

    def test_post_rotate_hook_error_caught(self):
        self.kr.add_post_rotate_hook(lambda rec: 1 / 0)
        self.kr.register_wallet("u1", "0xold")
        # Should not raise
        self.kr.record_rotation("u1", "0xold", "0xnew")


@pytest.mark.unit
class TestWalletManager:
    """Tests for the WalletManager class (requires KeyManager)."""

    @pytest.fixture(autouse=True)
    def _wallet_store(self, tmp_path):
        from codomyrmex.wallet.core import WalletManager

        self.mgr = WalletManager(storage_path=tmp_path)

    def test_reopen_reflects_rotation_and_deletion(self, tmp_path):
        from codomyrmex.wallet.core import WalletManager

        self.mgr.create_wallet("sample")
        rotated = self.mgr.rotate_keys("sample")
        reopened = WalletManager(tmp_path)
        assert reopened.get_wallet_address("sample") == rotated
        reopened.delete_wallet("sample")
        assert WalletManager(tmp_path).list_wallets() == {}

    def test_stale_manager_cannot_replace_another_registration(self, tmp_path):
        from codomyrmex.wallet.core import WalletManager

        other = WalletManager(tmp_path)
        created = self.mgr.create_wallet("sample")
        with pytest.raises(WalletError):
            other.create_wallet("sample")
        assert WalletManager(tmp_path).get_wallet_address("sample") == created

    def test_interrupted_creation_only_reclaims_its_own_reservation(self, tmp_path):
        from codomyrmex.wallet.core import WalletManager

        files = self.mgr._registration("sample")
        files.pending.write_text("{}")
        files.metadata.hardlink_to(files.pending)
        reopened = WalletManager(tmp_path)
        assert not reopened.has_wallet("sample")
        assert not files.metadata.exists()
        assert not files.pending.exists()
        created = reopened.create_wallet("sample")
        assert self.mgr.get_wallet_address("sample") == created

    def test_key_file_collision_during_publication_preserves_unregistered_file(
        self, tmp_path
    ):
        files = self.mgr._registration("sample")
        with pytest.raises(FileExistsError):
            with files.locked(), files.publish("0x" + "a" * 32, rotate=False):
                files.key.write_bytes(b"independent fixture")
                with files.key.open("xb"):
                    pass
        assert files.key.read_bytes() == b"independent fixture"
        assert not files.pending.exists()
        assert not files.metadata.exists()
        assert self.mgr.list_wallets() == {}

    def test_interrupted_rotation_recovers_before_reopen(self, tmp_path):
        from codomyrmex.wallet.core import WalletManager

        self.mgr.create_wallet("sample")
        before = self.mgr.backup_wallet("sample")
        files = self.mgr._registration("sample")
        # Materialize the on-disk state after replacing the first file, before
        # committing the second. A stopped writer has released its OS lock.
        files.pending.write_text("{}")
        files.previous.hardlink_to(files.key)
        replacement = tmp_path / "replacement"
        replacement.write_bytes(b"interrupted fixture")
        replacement.replace(files.key)

        reopened = WalletManager(tmp_path)
        restored = reopened.backup_wallet("sample")
        for field in ("wallet_id", "created_at", "key_hash"):
            assert restored[field] == before[field]
        assert not files.previous.exists()
        assert not files.pending.exists()

    def test_reopen_waits_for_failed_publication_and_sees_prior_generation(
        self, tmp_path
    ):
        from codomyrmex.wallet.core import WalletManager

        self.mgr.create_wallet("sample")
        before = self.mgr.backup_wallet("sample")
        files = self.mgr._registration("sample")
        started = Event()

        def read_registration():
            started.set()
            return WalletManager(tmp_path).backup_wallet("sample")

        reader = None
        with ThreadPoolExecutor(max_workers=1) as pool:
            with pytest.raises(FileNotFoundError):
                with files.locked(), files.publish("0x" + "a" * 32, rotate=True):
                    replacement = tmp_path / "replacement"
                    replacement.write_bytes(b"uncommitted fixture")
                    replacement.replace(files.key)
                    reader = pool.submit(read_registration)
                    assert started.wait(2)
                    with pytest.raises(TimeoutError):
                        reader.result(timeout=0.05)
                    # A real filesystem error before metadata publication.
                    (tmp_path / "missing").replace(files.metadata)
            assert reader is not None
            restored = reader.result(timeout=3)
        current = self.mgr.backup_wallet("sample")
        for field in ("wallet_id", "created_at", "key_hash"):
            assert before[field] == restored[field] == current[field]
        assert not files.previous.exists()
        assert not files.pending.exists()

    def test_two_managers_serialize_rotation_and_deletion(self, tmp_path):
        from codomyrmex.wallet.core import WalletManager

        self.mgr.create_wallet("sample")
        other = WalletManager(tmp_path)
        barrier = Barrier(2, timeout=3)

        def rotate(manager):
            barrier.wait()
            return manager.rotate_keys("sample")

        with ThreadPoolExecutor(max_workers=2) as pool:
            rotations = [pool.submit(rotate, manager) for manager in (self.mgr, other)]
            addresses = {operation.result(timeout=5) for operation in rotations}
        assert len(addresses) == 2
        current = WalletManager(tmp_path).get_wallet_address("sample")
        assert current in addresses
        assert self.mgr.list_wallets() == other.list_wallets() == {"sample": current}

        def delete():
            barrier.wait()
            return other.delete_wallet("sample")

        with ThreadPoolExecutor(max_workers=2) as pool:
            rotating = pool.submit(rotate, self.mgr)
            deleting = pool.submit(delete)
            assert deleting.result(timeout=5)
            try:
                rotated = rotating.result(timeout=5)
            except WalletNotFoundError:
                pass  # Deletion held the lock first.
            else:
                assert rotated not in addresses
        assert self.mgr.get_wallet_address("sample") is None
        assert other.list_wallets() == WalletManager(tmp_path).list_wallets() == {}
        with pytest.raises(WalletNotFoundError):
            self.mgr.rotate_keys("sample")

    def test_recovery_keeps_a_committed_rotation_and_restores_an_interrupted_delete(
        self, tmp_path
    ):
        from codomyrmex.wallet.core import WalletManager

        self.mgr.create_wallet("sample")
        files = self.mgr._registration("sample")
        prior = tmp_path / "prior"
        prior.hardlink_to(files.key)
        committed = self.mgr.rotate_keys("sample")
        current = self.mgr.backup_wallet("sample")
        # A previous link alone can remain after committing the metadata.
        prior.replace(files.previous)
        assert WalletManager(tmp_path).get_wallet_address("sample") == committed
        assert not files.previous.exists()
        # The old metadata still exists if deletion stopped after its first step.
        files.key.replace(files.previous)
        recovered = WalletManager(tmp_path).backup_wallet("sample")
        assert recovered["wallet_id"] == committed
        assert recovered["key_hash"] == current["key_hash"]
        assert not files.previous.exists()

    def test_legacy_registration_is_local_and_cannot_relabel_persisted_data(
        self, tmp_path
    ):
        from codomyrmex.wallet.core import WalletManager

        (tmp_path / "wallet_legacy_private.key").write_bytes(b"legacy fixture")
        assert self.mgr.register_wallet("legacy", "known")
        assert self.mgr.get_wallet_address("legacy") == "known"
        assert not WalletManager(tmp_path).has_wallet("legacy")
        address = self.mgr.create_wallet("sample")
        assert not self.mgr.register_wallet("sample", "different")
        assert self.mgr.get_wallet_address("sample") == address

    def test_create_wallet(self):
        addr = self.mgr.create_wallet("u1")
        assert addr.startswith("0x")
        assert self.mgr.has_wallet("u1")

    def test_create_duplicate_raises(self):
        self.mgr.create_wallet("u1")
        with pytest.raises(WalletError, match="already has a wallet"):
            self.mgr.create_wallet("u1")

    def test_get_wallet_address(self):
        addr = self.mgr.create_wallet("u1")
        assert self.mgr.get_wallet_address("u1") == addr

    def test_get_wallet_address_nonexistent(self):
        assert self.mgr.get_wallet_address("fake") is None

    def test_sign_and_verify(self):
        self.mgr.create_wallet("u1")
        msg = b"hello world"
        sig = self.mgr.sign_message("u1", msg)
        assert isinstance(sig, bytes)
        assert self.mgr.verify_signature("u1", msg, sig) is True

    def test_verify_wrong_signature(self):
        self.mgr.create_wallet("u1")
        msg = b"hello world"
        assert self.mgr.verify_signature("u1", msg, b"bad_sig") is False

    def test_sign_no_wallet_raises(self):
        with pytest.raises(WalletNotFoundError):
            self.mgr.sign_message("fake", b"msg")

    def test_rotate_keys(self):
        old_addr = self.mgr.create_wallet("u1")
        new_addr = self.mgr.rotate_keys("u1")
        assert new_addr != old_addr
        assert self.mgr.get_wallet_address("u1") == new_addr

    def test_delete_wallet(self):
        self.mgr.create_wallet("u1")
        assert self.mgr.delete_wallet("u1") is True
        assert not self.mgr.has_wallet("u1")

    def test_delete_nonexistent_raises(self):
        with pytest.raises(WalletNotFoundError):
            self.mgr.delete_wallet("fake")

    def test_list_wallets(self):
        self.mgr.create_wallet("u1")
        self.mgr.create_wallet("u2")
        wallets = self.mgr.list_wallets()
        assert len(wallets) == 2
        assert "u1" in wallets
        assert "u2" in wallets

    def test_backup_wallet(self):
        self.mgr.create_wallet("u1")
        backup = self.mgr.backup_wallet("u1")
        assert backup["user_id"] == "u1"
        assert "key_hash" in backup
        assert "wallet_id" in backup
