"""Smart contract models and data types."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from .utils import (
    compute_selector,
    encode_address,
    encode_function_call,
    encode_uint256,
    is_valid_address,
)


class Network(Enum):
    """Blockchain networks."""

    ETHEREUM = "ethereum"
    POLYGON = "polygon"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    BASE = "base"
    SOLANA = "solana"


class TransactionStatus(Enum):
    """Transaction status."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"


_EVM_NETWORKS = frozenset(
    {
        Network.ETHEREUM,
        Network.POLYGON,
        Network.ARBITRUM,
        Network.OPTIMISM,
        Network.BASE,
    }
)


@dataclass
class Address:
    """Blockchain address."""

    value: str
    network: Network = Network.ETHEREUM

    def __str__(self) -> str:
        """Return human-readable string."""
        return self.value

    @property
    def is_valid(self) -> bool:
        if self.network in _EVM_NETWORKS:
            return len(self.value) == 42 and self.value.startswith("0x")
        return len(self.value) > 0


@dataclass
class Transaction:
    """A blockchain transaction."""

    hash: str
    from_address: Address
    to_address: Address
    value: int  # In wei/lamports
    data: str = ""
    gas_limit: int = 21000
    gas_price: int = 0
    nonce: int = 0
    status: TransactionStatus = TransactionStatus.PENDING
    block_number: int | None = None
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class ContractFunction:
    """A smart contract function."""

    name: str
    inputs: list[dict[str, str]] = field(default_factory=list)
    outputs: list[dict[str, str]] = field(default_factory=list)
    payable: bool = False
    view: bool = False

    def encode_call(self, *args) -> str:
        """Encode supported static ABI types, rejecting incomplete calls."""
        if len(args) != len(self.inputs):
            raise ValueError(f"Expected {len(self.inputs)} arguments, got {len(args)}")

        types = [item["type"] for item in self.inputs]
        words = []
        for kind, value in zip(types, args, strict=True):
            if kind == "address":
                address = str(value) if isinstance(value, Address) else value
                if (
                    not isinstance(address, str)
                    or len(address) != 42
                    or not is_valid_address(address)
                ):
                    raise ValueError(
                        "Expected an address with 40 hex digits and 0x prefix"
                    )
                words.append(encode_address(address))
            elif kind == "uint256":
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or not 0 <= value < 2**256
                ):
                    raise ValueError("Expected a uint256 integer")
                words.append(encode_uint256(value))
            elif kind == "bool":
                if not isinstance(value, bool):
                    raise ValueError("Expected a boolean")
                words.append(encode_uint256(int(value)))
            else:
                raise ValueError(f"Unsupported ABI type: {kind}")
        selector = compute_selector(f"{self.name}({','.join(types)})")
        return encode_function_call(selector, *words)
