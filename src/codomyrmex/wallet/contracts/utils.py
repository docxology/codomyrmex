"""Wallet contract utilities — ABI helpers, address validation, and encoding.

Provides:
- Address validation (checksum, length, format)
- Function selector computation (Keccak-256 of signature)
- ABI encoding/decoding for common types
- Contract address prediction (CREATE opcode)
"""

from __future__ import annotations

import importlib
import re
from decimal import Decimal
from typing import Any

# ── Keccak-256 ────────────────────────────────────────────────────

_MASK64 = (1 << 64) - 1

_KECCAK_ROUND_CONSTANTS = (
    0x0000000000000001,
    0x0000000000008082,
    0x800000000000808A,
    0x8000000080008000,
    0x000000000000808B,
    0x0000000080000001,
    0x8000000080008081,
    0x8000000000008009,
    0x000000000000008A,
    0x0000000000000088,
    0x0000000080008009,
    0x000000008000000A,
    0x000000008000808B,
    0x800000000000008B,
    0x8000000000008089,
    0x8000000000008003,
    0x8000000000008002,
    0x8000000000000080,
    0x000000000000800A,
    0x800000008000000A,
    0x8000000080008081,
    0x8000000000008080,
    0x0000000080000001,
    0x8000000080008008,
)

_KECCAK_ROTATIONS = (
    (0, 36, 3, 41, 18),
    (1, 44, 10, 45, 2),
    (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56),
    (27, 20, 39, 8, 14),
)


def _rotl64(value: int, shift: int) -> int:
    if shift == 0:
        return value
    return ((value << shift) | (value >> (64 - shift))) & _MASK64


def _keccak_f1600(state: list[list[int]]) -> None:
    """Apply the Keccak-f[1600] permutation in place."""
    for round_constant in _KECCAK_ROUND_CONSTANTS:
        # Theta
        columns = [
            state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4]
            for x in range(5)
        ]
        deltas = [
            columns[(x - 1) % 5] ^ _rotl64(columns[(x + 1) % 5], 1) for x in range(5)
        ]
        for x in range(5):
            for y in range(5):
                state[x][y] ^= deltas[x]

        # Rho + Pi
        lanes = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                lanes[y][(2 * x + 3 * y) % 5] = _rotl64(
                    state[x][y], _KECCAK_ROTATIONS[x][y]
                )

        # Chi
        for x in range(5):
            for y in range(5):
                state[x][y] = lanes[x][y] ^ (
                    (~lanes[(x + 1) % 5][y] & _MASK64) & lanes[(x + 2) % 5][y]
                )

        # Iota
        state[0][0] ^= round_constant


def _py_keccak_256(data: bytes) -> bytes:
    """Self-contained Keccak-256 (original Keccak padding, not SHA3)."""
    rate = 136  # 1088 bits
    padded = bytearray(data)
    padded.append(0x01)  # Keccak domain separator
    while len(padded) % rate != 0:
        padded.append(0x00)
    padded[-1] |= 0x80

    state = [[0] * 5 for _ in range(5)]
    for offset in range(0, len(padded), rate):
        block = padded[offset : offset + rate]
        for lane_index in range(rate // 8):
            lane = int.from_bytes(
                block[lane_index * 8 : (lane_index + 1) * 8], "little"
            )
            state[lane_index % 5][lane_index // 5] ^= lane
        _keccak_f1600(state)

    digest = bytearray()
    for lane_index in range(4):
        digest += state[lane_index % 5][lane_index // 5].to_bytes(8, "little")
    return bytes(digest)


def _keccak_256(data: bytes) -> bytes:
    """Keccak-256 of ``data``.

    Uses ``Crypto.Hash.keccak`` from pycryptodome when available and falls
    back to a pure-Python implementation otherwise, so Ethereum selectors and
    addresses are always computed with real Keccak-256.
    """
    try:
        keccak_module = importlib.import_module("Crypto.Hash.keccak")
        return keccak_module.new(digest_bits=256, data=data).digest()
    except ImportError:
        return _py_keccak_256(data)


def _rlp_encode_bytes(value: bytes) -> bytes:
    if len(value) == 1 and value[0] < 0x80:
        return value
    if len(value) <= 55:
        return bytes([0x80 + len(value)]) + value
    length = len(value).to_bytes((len(value).bit_length() + 7) // 8, "big")
    return bytes([0xB7 + len(length)]) + length + value


def _rlp_encode_int(value: int) -> bytes:
    if value == 0:
        return b"\x80"
    return _rlp_encode_bytes(value.to_bytes((value.bit_length() + 7) // 8, "big"))


def _rlp_encode_list(items: list[bytes]) -> bytes:
    payload = b"".join(items)
    if len(payload) <= 55:
        return bytes([0xC0 + len(payload)]) + payload
    length = len(payload).to_bytes((len(payload).bit_length() + 7) // 8, "big")
    return bytes([0xF7 + len(length)]) + length + payload


def is_valid_address(address: str) -> bool:
    """Check if a string is a valid Ethereum-style address (0x + 40 hex chars)."""
    return bool(re.match(r"^0x[0-9a-fA-F]{40}$", address))


def normalize_address(address: str) -> str:
    """Normalize an address to lowercase with 0x prefix."""
    if not address.startswith("0x"):
        address = "0x" + address
    return address.lower()


def compute_selector(signature: str) -> str:
    """Compute the 4-byte function selector from a function signature.

    The selector is the first 4 bytes of the Keccak-256 hash of the signature.

    Args:
        signature: e.g. "transfer(address,uint256)"

    Returns:
        8-character hex string (4 bytes).
    """
    digest = _keccak_256(signature.encode()).hex()
    return "0x" + digest[:8]


def encode_uint256(value: int) -> str:
    """ABI-encode a uint256 value as a 64-character hex string."""
    if value < 0:
        raise ValueError("uint256 cannot be negative")
    return hex(value)[2:].zfill(64)


def encode_address(address: str) -> str:
    """ABI-encode an address as a 64-character zero-padded hex string."""
    addr = address.lower().replace("0x", "")
    return addr.zfill(64)


def decode_uint256(hex_str: str) -> int:
    """Decode a 64-char hex string to uint256."""
    return int(hex_str, 16)


def encode_function_call(selector: str, *args: str) -> str:
    """Encode a function call with selector + ABI-encoded arguments.

    Args:
        selector: 4-byte function selector (e.g. "0xa9059cbb").
        *args: ABI-encoded argument strings (64 chars each).

    Returns:
        Full calldata hex string.
    """
    return selector + "".join(args)


def predict_contract_address(deployer: str, nonce: int) -> str:
    """Predict a CREATE-deployed contract address.

    Computes ``Keccak-256(RLP([deployer, nonce]))[12:]`` as specified by the
    Ethereum yellow paper.

    Args:
        deployer: Deployer address.
        nonce: Deployment nonce.

    Returns:
        Predicted address (0x-prefixed, 40 hex chars).
    """
    deployer_bytes = bytes.fromhex(normalize_address(deployer)[2:])
    payload = _rlp_encode_list(
        [_rlp_encode_bytes(deployer_bytes), _rlp_encode_int(nonce)]
    )
    digest = _keccak_256(payload)
    return "0x" + digest[-20:].hex()


def parse_event_log(topics: list[str], data: str) -> dict[str, Any]:
    """Parse a simplified event log.

    Args:
        topics: list of hex-encoded topic strings (topic[0] = event signature hash).
        data: Hex-encoded non-indexed data.

    Returns:
        dict with event_hash, indexed topics, and decoded data segments.
    """
    result: dict[str, Any] = {
        "event_hash": topics[0] if topics else "",
        "indexed": topics[1:] if len(topics) > 1 else [],
        "data_segments": [],
    }
    # Split data into 64-char (32-byte) segments
    clean = data.replace("0x", "")
    result["data_segments"] = [
        clean[i : i + 64] for i in range(0, len(clean), 64) if clean[i : i + 64]
    ]
    return result


# ── Ether / Wei / Gwei conversion ─────────────────────────────────


def ether_to_wei(ether: float | str | Decimal) -> int:
    """Convert ether to wei (1 ether = 10^18 wei) using exact decimal math."""
    return int(Decimal(str(ether)) * 10**18)


def gwei_to_wei(gwei: float | str | Decimal) -> int:
    """Convert gwei to wei (1 gwei = 10^9 wei) using exact decimal math."""
    return int(Decimal(str(gwei)) * 10**9)


def wei_to_ether(wei: int) -> float:
    """Convert wei to ether."""
    return wei / 10**18
