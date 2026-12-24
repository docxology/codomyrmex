"""Tests for Ethereum wallet contract utility helpers."""

from __future__ import annotations

import pytest

from codomyrmex.wallet.contracts.utils import (
    compute_selector,
    ether_to_wei,
    gwei_to_wei,
    predict_contract_address,
)


@pytest.mark.unit
class TestComputeSelector:
    """Function selectors must use Keccak-256, not SHA-256."""

    def test_erc20_transfer_selector(self) -> None:
        assert compute_selector("transfer(address,uint256)") == "0xa9059cbb"

    def test_erc20_balance_of_selector(self) -> None:
        assert compute_selector("balanceOf(address)") == "0x70a08231"


@pytest.mark.unit
class TestPredictContractAddress:
    """CREATE address prediction must use RLP + Keccak-256."""

    def test_known_create_vector(self) -> None:
        address = predict_contract_address(
            "0x6ac7ea33f8831ea9dcc53393aaa88b25a785dbf0", 0
        )
        assert address == "0xcd234a471b72ba2f1ccf0a70fcaba648a5eecd8d"

    def test_nonce_changes_address(self) -> None:
        deployer = "0x6ac7ea33f8831ea9dcc53393aaa88b25a785dbf0"
        assert predict_contract_address(deployer, 0) != predict_contract_address(
            deployer, 1
        )


@pytest.mark.unit
class TestWeiConversions:
    """Wei conversions must not suffer float precision loss."""

    def test_ether_to_wei_decimal_amounts(self) -> None:
        assert ether_to_wei(1.1) == 1100000000000000000
        assert ether_to_wei(1234.5678) == 1234567800000000000000
        assert ether_to_wei(0.001) == 10**15

    def test_ether_to_wei_accepts_decimal_and_str(self) -> None:
        from decimal import Decimal

        assert ether_to_wei(Decimal("2.5")) == 2500000000000000000
        assert ether_to_wei("2.5") == 2500000000000000000

    def test_gwei_to_wei_decimal_amounts(self) -> None:
        assert gwei_to_wei(1.1) == 1100000000
