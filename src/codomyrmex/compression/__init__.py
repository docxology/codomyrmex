"""
Compression module for Codomyrmex.

This module provides data compression utilities and archive handling:
- gzip, zlib, and ZIP format support
- Configurable compression levels
- Stream-based compression
- Automatic format detection
- File compression utilities
- Archive creation and extraction
"""

import contextlib
from pathlib import Path
from typing import Optional

from codomyrmex.exceptions import CodomyrmexError

from .archives.archive_manager import ArchiveManager
from .core.compressor import (
    CompressionError,
    Compressor,
    auto_decompress,
    compress_data,
    decompress_data,
)
from .engines.parallel import ParallelCompressor
from .engines.zstd_compressor import ZstdCompressor

# Shared schemas for cross-module interop
with contextlib.suppress(ImportError):
    from codomyrmex.validation.schemas import Result, ResultStatus


def cli_commands():
    """Return CLI commands for the compression module."""
    return {
        "algorithms": {
            "help": "list available compression algorithms",
            "handler": lambda **kwargs: print(
                "Compression Algorithms:\n"
                "  - gzip: GNU zip (default, level 1-9)\n"
                "  - zlib: zlib deflate compression\n"
                "  - zip: ZIP archive format\n"
                "  - zstd: Zstandard compression (fast)\n"
                "  - parallel: Multi-threaded compression"
            ),
        },
        "stats": {
            "help": "Show compression module statistics",
            "handler": lambda **kwargs: print(
                "Compression Stats:\n"
                f"  Compressor: {Compressor.__name__} (available)\n"
                f"  Archive Manager: {ArchiveManager.__name__} (available)\n"
                f"  Zstd Compressor: {ZstdCompressor.__name__} (available)\n"
                f"  Parallel Compressor: {ParallelCompressor.__name__} (available)\n"
                "  Auto-decompress: available\n"
                "  Supported formats: gzip, zlib, zip, zstd"
            ),
        },
    }


__all__ = [
    "ArchiveManager",
    "CompressionError",
    # Classes
    "Compressor",
    "ParallelCompressor",
    "ZstdCompressor",
    "auto_decompress",
    # CLI
    "cli_commands",
    # Functions
    "compress",
    "compress_data",
    "compress_file",
    "decompress",
    "decompress_data",
    "decompress_file",
    "get_compressor",
]


__version__ = "1.0.0"


def compress(data: bytes, level: int = 6, format: str = "gzip") -> bytes:
    """Compress data."""
    compressor = Compressor(format=format)
    return compressor.compress(data, level)


def decompress(data: bytes, format: str | None = None) -> bytes:
    """Decompress data, detecting the compression format when omitted."""
    if format is None:
        return auto_decompress(data)
    compressor = Compressor(format=format)
    return compressor.decompress(data)


def get_compressor(format: str = "gzip") -> Compressor:
    """Get a compressor instance."""
    return Compressor(format=format)


def compress_file(
    input_path: str,
    output_path: str | None = None,
    format: str = "gzip",
    level: int = 6,
) -> str:
    """Compress a file."""
    compressor = Compressor(format=format)
    return compressor.compress_file(input_path, output_path, level)


def decompress_file(
    input_path: str, output_path: str | None = None, format: str = "gzip"
) -> str:
    """Decompress a file."""
    compressor = Compressor(format=format)
    return compressor.decompress_file(input_path, output_path)
