#!/usr/bin/env python3
"""
Data compression and decompression utilities.

Usage:
    python compress_utils.py <command> <file> [options]
    python compress_utils.py compress notes.txt --format bz2
    python compress_utils.py compress notes.txt --format bz2 --overwrite
"""

import argparse
import bz2
import gzip
import os
import shutil
import stat
import sys
import tarfile
import tempfile
import zipfile
import zlib
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO, cast


def format_size(size: float) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def _check_destination(
    input_path: Path, output: Path, *, overwrite: bool
) -> os.stat_result | None:
    """Allow replacement only of a distinct regular file with one link."""
    try:
        existing = output.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(existing.st_mode):
        raise ValueError("Destination must not be a symbolic link")
    if not stat.S_ISREG(existing.st_mode):
        raise ValueError("Destination must be a regular file")
    if os.path.samestat(existing, input_path.stat()):
        raise ValueError("Input and output files must differ")
    if existing.st_nlink != 1:
        raise ValueError("Destination must not have other hard links")
    if not overwrite:
        raise FileExistsError(
            f"{output} already exists. Use --overwrite to replace it."
        )
    return existing


@contextmanager
def _staged_output(
    input_path: Path, output: Path, *, overwrite: bool
) -> Generator[BinaryIO, None, None]:
    """Publish only after the caller has closed the input and codec successfully."""
    previous = _check_destination(input_path, output, overwrite=overwrite)
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as target:
            staged = Path(target.name)
            yield cast("BinaryIO", target.file)

        if previous is None:
            # A late arrival must survive even if --overwrite was requested.
            output.hardlink_to(staged)
        else:
            current = _check_destination(input_path, output, overwrite=overwrite)
            if current is None or not os.path.samestat(previous, current):
                raise FileExistsError(
                    f"Destination changed during processing: {output}"
                )
            staged.replace(output)
            staged = None
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def compress_gzip(
    input_path: Path, output_path: Path | None = None, *, overwrite: bool = False
) -> dict[str, Any]:
    """Compress a file with gzip, replacing existing output only on request."""
    return compress_file(input_path, output_path, "gzip", overwrite=overwrite)


def compress_file(
    input_path: Path, output_path: Path | None, fmt: str, *, overwrite: bool = False
) -> dict[str, Any]:
    """Compress a file and publish the complete archive in the requested format."""
    suffix = {"gzip": ".gz", "bz2": ".bz2"}[fmt]
    output = output_path or input_path.with_suffix(input_path.suffix + suffix)
    with (
        _staged_output(input_path, output, overwrite=overwrite) as staged,
        input_path.open("rb") as source,
    ):
        original = os.fstat(source.fileno()).st_size
        # Keep the private staging name out of the gzip header.
        with (
            gzip.GzipFile(filename=output.name, mode="wb", fileobj=staged)
            if fmt == "gzip"
            else bz2.open(staged, "wb")
        ) as target:
            shutil.copyfileobj(source, target)
        compressed = staged.tell()

    return {
        "output": str(output),
        "original_size": original,
        "compressed_size": compressed,
        "ratio": compressed / original if original > 0 else 0,
    }


def decompress_gzip(
    input_path: Path, output_path: Path | None = None, *, overwrite: bool = False
) -> dict[str, Any]:
    """Decode a complete gzip or bzip2 stream before publishing the output."""
    output = output_path or input_path.with_suffix("")
    if output_path is None and output == input_path:
        output = input_path.with_suffix(".decompressed")
    with (
        _staged_output(input_path, output, overwrite=overwrite) as target,
        input_path.open("rb") as stream,
    ):
        header = stream.read(3)
        if header == b"BZh":
            opener = bz2.open
        elif header.startswith(b"\x1f\x8b"):
            opener = gzip.open
        else:
            raise ValueError("Expected a gzip or bzip2 archive")
        stream.seek(0)

        with opener(stream, "rb") as source:
            shutil.copyfileobj(source, target)
        size = target.tell()

    return {"output": str(output), "size": size}


def analyze_archive(path: Path) -> dict[str, Any]:
    """Analyze archive contents."""
    info: dict[str, Any] = {"type": "unknown", "files": 0, "total_size": 0}

    suffix = path.suffix.lower()

    if suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            info["type"] = "zip"
            info["files"] = len(zf.namelist())
            info["total_size"] = sum(i.file_size for i in zf.infolist())
            info["contents"] = zf.namelist()[:10]

    elif suffix in [".tar", ".gz", ".tgz", ".bz2"]:
        mode = "r:*"
        with tarfile.open(path, mode) as tf:
            info["type"] = "tar"
            members = tf.getmembers()
            info["files"] = len(members)
            info["total_size"] = sum(m.size for m in members)
            info["contents"] = [m.name for m in members[:10]]

    return info


def main():
    # Auto-injected: Load configuration
    import yaml

    config_path = (
        Path(__file__).resolve().parent.parent.parent
        / "config"
        / "compression"
        / "config.yaml"
    )
    if config_path.exists():
        with open(config_path) as f:
            yaml.safe_load(f) or {}
            print("Loaded config from config/compression/config.yaml")

    parser = argparse.ArgumentParser(description="Compression utilities")
    subparsers = parser.add_subparsers(dest="command")

    # Compress command
    comp = subparsers.add_parser("compress", help="Compress a file")
    comp.add_argument("file", help="File to compress")
    comp.add_argument("--output", "-o", help="Output file")
    comp.add_argument("--format", "-f", choices=["gzip", "bz2"], default="gzip")

    # Decompress command
    decomp = subparsers.add_parser("decompress", help="Decompress a file")
    decomp.add_argument("file", help="File to decompress")
    decomp.add_argument("--output", "-o", help="Output file")
    for command in (comp, decomp):
        command.add_argument(
            "--overwrite",
            action="store_true",
            help="Replace an existing regular file only after successful processing",
        )

    # Analyze command
    analyze = subparsers.add_parser("analyze", help="Analyze archive")
    analyze.add_argument("file", help="Archive file")

    args = parser.parse_args()

    if not args.command:
        print("🗜️  Compression Utilities\n")
        print("Commands:")
        print("  compress   - Compress a file (gzip/bz2)")
        print("  decompress - Decompress a file")
        print("  analyze    - Analyze archive contents")
        return 0

    if args.command == "compress":
        path = Path(args.file)
        if not path.exists():
            print(f"❌ File not found: {args.file}")
            return 1

        output = Path(args.output) if args.output else None
        try:
            result = compress_file(path, output, args.format, overwrite=args.overwrite)
        except (OSError, ValueError, zlib.error) as exc:
            print(f"Compression failed: {exc}", file=sys.stderr)
            return 1

        print(f"🗜️  Compressed: {path.name}\n")
        print(f"   Output: {result['output']}")
        print(f"   Original: {format_size(result['original_size'])}")
        print(f"   Compressed: {format_size(result['compressed_size'])}")
        print(f"   Ratio: {result['ratio']:.1%}")

    elif args.command == "decompress":
        path = Path(args.file)
        if not path.exists():
            print(f"❌ File not found: {args.file}")
            return 1

        output = Path(args.output) if args.output else None
        try:
            result = decompress_gzip(path, output, overwrite=args.overwrite)
        except (EOFError, OSError, ValueError, zlib.error) as exc:
            print(f"Decompression failed: {exc}", file=sys.stderr)
            return 1

        print(f"📦 Decompressed: {path.name}\n")
        print(f"   Output: {result['output']}")
        print(f"   Size: {format_size(result['size'])}")

    elif args.command == "analyze":
        path = Path(args.file)
        if not path.exists():
            print(f"❌ File not found: {args.file}")
            return 1

        info = analyze_archive(path)
        print(f"📦 Archive: {path.name}\n")
        print(f"   Type: {info['type']}")
        print(f"   Files: {info['files']}")
        print(f"   Total size: {format_size(info['total_size'])}")
        if info.get("contents"):
            print("   Contents:")
            for c in info["contents"]:
                print(f"      - {c}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
