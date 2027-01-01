"""Tests for wallet MCP tools."""

from __future__ import annotations

import tempfile


class TestWalletCreate:
    """Tests for wallet_create MCP tool."""

    def test_create_wallet_success(self):
        from codomyrmex.wallet.mcp_tools import wallet_create

        with tempfile.TemporaryDirectory() as tmpdir:
            result = wallet_create(user_id="test_user_1", storage_path=tmpdir)
            assert result["status"] == "success"
            assert result["user_id"] == "test_user_1"
            assert result["wallet_address"].startswith("0x")

    def test_reopen_and_refuse_duplicate_creation(self, tmp_path):
        from codomyrmex.wallet.mcp_tools import (
            wallet_create,
            wallet_get_address,
            wallet_list,
        )

        storage = str(tmp_path / "first")
        created = wallet_create("account", storage_path=storage)
        assert created["status"] == "success"
        address = created["wallet_address"]
        assert wallet_create("account", storage_path=storage)["status"] == "error"
        found = wallet_get_address("account", storage_path=storage)
        assert found["has_wallet"]
        assert found["wallet_address"] == address
        assert wallet_list(storage_path=storage)["wallets"] == {"account": address}
        assert wallet_list(storage_path=str(tmp_path / "second"))["count"] == 0

    def test_incomplete_registration_is_not_overwritten(self, tmp_path):
        from codomyrmex.wallet.mcp_tools import wallet_create, wallet_list

        metadata = tmp_path / "wallet_sample_private.wallet.json"
        metadata.write_text("{}")
        assert wallet_create("sample", storage_path=str(tmp_path))["status"] == "error"
        # A permanent lock file keeps all processes on the same inode.
        assert {path.name for path in tmp_path.iterdir()} == {
            metadata.name,
            "wallet_sample_private.wallet.lock",
        }
        assert metadata.read_text() == "{}"
        assert wallet_list(storage_path=str(tmp_path))["count"] == 0

    def test_existing_unregistered_file_is_preserved(self, tmp_path):
        from codomyrmex.wallet.mcp_tools import wallet_create, wallet_list

        existing = tmp_path / "wallet_legacy_private.key"
        existing.write_bytes(b"fixture")
        assert wallet_create("legacy", storage_path=str(tmp_path))["status"] == "error"
        assert existing.read_bytes() == b"fixture"
        assert wallet_list(storage_path=str(tmp_path))["count"] == 0


class TestWalletGetAddress:
    """Tests for wallet_get_address MCP tool."""

    def test_get_address_no_wallet(self):
        from codomyrmex.wallet.mcp_tools import wallet_get_address

        with tempfile.TemporaryDirectory() as tmpdir:
            result = wallet_get_address(user_id="unknown_user", storage_path=tmpdir)
            assert result["status"] == "success"
            assert result["has_wallet"] is False
            assert result["wallet_address"] is None

    def test_get_address_callable(self):
        from codomyrmex.wallet.mcp_tools import wallet_get_address

        assert callable(wallet_get_address)


class TestWalletList:
    """Tests for wallet_list MCP tool."""

    def test_list_empty(self):
        from codomyrmex.wallet.mcp_tools import wallet_list

        with tempfile.TemporaryDirectory() as tmpdir:
            result = wallet_list(storage_path=tmpdir)
            assert result["status"] == "success"
            assert result["count"] == 0
            assert result["wallets"] == {}

    def test_list_callable(self):
        from codomyrmex.wallet.mcp_tools import wallet_list

        assert callable(wallet_list)
