#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Generate and manage project documentation.

Usage:
    python doc_generator.py PATH [--format markdown|json] [--output DIRECTORY]
    python doc_generator.py PATH --format json --output DIRECTORY --overwrite

JSON output preserves source subdirectories. Use --overwrite only to refresh
existing module documents in a dedicated output tree.
"""

import argparse
import ast
import json
import logging
import os
import secrets
import stat
import sys
import unicodedata
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

try:
    import codomyrmex
except ImportError:
    project_root = Path(__file__).resolve().parent.parent.parent
    sys.path.insert(0, str(project_root / "src"))

logger = logging.getLogger(__name__)


def extract_module_info(file_path: Path) -> dict:
    """Extract info from a Python module."""
    with open(file_path) as f:
        source = f.read()

    info = {
        "name": file_path.stem,
        "docstring": None,
        "functions": [],
        "classes": [],
    }

    try:
        tree = ast.parse(source)
        info["docstring"] = ast.get_docstring(tree)

        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.FunctionDef):
                info["functions"].append(
                    {
                        "name": node.name,
                        "docstring": ast.get_docstring(node),
                        "args": [a.arg for a in node.args.args],
                    }
                )
            elif isinstance(node, ast.ClassDef):
                methods = []
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        methods.append(item.name)
                info["classes"].append(
                    {
                        "name": node.name,
                        "docstring": ast.get_docstring(node),
                        "methods": methods,
                    }
                )
    except Exception as e:
        logger.debug("Could not parse %s: %s", file_path, e)

    return info


def generate_markdown(info: dict) -> str:
    """Generate markdown documentation."""
    lines = [f"# {info['name']}\n"]

    if info["docstring"]:
        lines.append(f"{info['docstring']}\n")

    if info["classes"]:
        lines.append("## Classes\n")
        for cls in info["classes"]:
            lines.append(f"### `{cls['name']}`\n")
            if cls["docstring"]:
                lines.append(f"{cls['docstring']}\n")
            if cls["methods"]:
                lines.append("**Methods:**\n")
                for m in cls["methods"]:
                    lines.append(f"- `{m}()`\n")
            lines.append("")

    if info["functions"]:
        lines.append("## Functions\n")
        for func in info["functions"]:
            args = ", ".join(func["args"])
            lines.append(f"### `{func['name']}({args})`\n")
            if func["docstring"]:
                lines.append(f"{func['docstring']}\n")
            lines.append("")

    return "\n".join(lines)


def _render_json(info: dict) -> str:
    return json.dumps(info, indent=2, ensure_ascii=False) + "\n"


def _module_document(text: str, name: str) -> bool:
    """Recognize this generator's exact layout before allowing replacement."""
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError):
        return False
    if (
        not isinstance(doc, dict)
        or list(doc) != ["name", "docstring", "functions", "classes"]
        or doc["name"] != name
        or not isinstance(doc["docstring"], str | None)
    ):
        return False
    for group, members in (("functions", "args"), ("classes", "methods")):
        if not isinstance(doc[group], list):
            return False
        for item in doc[group]:
            if (
                not isinstance(item, dict)
                or list(item) != ["name", "docstring", members]
                or not isinstance(item["name"], str)
                or not isinstance(item["docstring"], str | None)
                or not isinstance(item[members], list)
                or not all(isinstance(value, str) for value in item[members])
            ):
                return False
    return text == _render_json(doc)


def _linked(entry: os.stat_result) -> bool:
    # Windows junctions and other reparse points can also redirect traversal.
    return stat.S_ISLNK(entry.st_mode) or bool(
        getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


@contextmanager
def _json_directory(
    root: Path, directory: Path, *, create: bool
) -> Generator[int | None, None, None]:
    """Check each component before descent and pin POSIX operations to its fd."""
    root = root.absolute()
    directory = directory.absolute()
    if not directory.is_relative_to(root) or any(
        part.casefold() in {"..", ".git"} for part in directory.parts
    ):
        raise ValueError("Unsafe JSON output directory")
    fd = None
    try:
        for folder in (*reversed(directory.parents), directory):
            name = folder if fd is None else folder.name
            try:
                entry = os.lstat(name, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(name, dir_fd=fd)
                entry = os.lstat(name, dir_fd=fd)
            if _linked(entry) or not stat.S_ISDIR(entry.st_mode):
                raise ValueError(f"Expected an unlinked directory at {folder}")
            if os.name == "posix":
                child = os.open(
                    name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
                )
                if fd is not None:
                    os.close(fd)
                fd = child
            if folder != root and folder.is_relative_to(root):
                marker = folder / ".git" if fd is None else ".git"
                try:
                    os.lstat(marker, dir_fd=fd)
                except FileNotFoundError:
                    continue
                raise ValueError(f"Nested repository at {folder}")
        yield fd
    finally:
        if fd is not None:
            os.close(fd)


def _existing_json(
    root: Path, output: Path, inputs: set[tuple[int, int]], *, overwrite: bool
) -> os.stat_result | None:
    """Probe without creating directories or following the destination."""
    try:
        with _json_directory(root, output.parent, create=False) as fd:
            name = output if fd is None else output.name
            previous = os.lstat(name, dir_fd=fd)
            if _linked(previous) or not stat.S_ISREG(previous.st_mode):
                raise ValueError("Expected an unlinked regular file")
            if (previous.st_dev, previous.st_ino) in inputs:
                raise ValueError("Destination aliases an input")
            if previous.st_nlink != 1:
                raise ValueError("Destination has other hard links")
            if not overwrite:
                raise FileExistsError("Use --overwrite to refresh a module document")

            def opener(path: str, flags: int) -> int:
                flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                return os.open(path, flags, dir_fd=fd)

            with open(name, encoding="utf-8", opener=opener) as current:
                if not os.path.samestat(previous, os.fstat(current.fileno())):
                    raise FileExistsError("Destination changed during validation")
                if not _module_document(current.read(), output.stem):
                    raise ValueError("Refusing to overwrite unrelated content")
            return previous
    except FileNotFoundError:
        return None


@contextmanager
def _stage_json(
    root: Path, output: Path, previous: os.stat_result | None
) -> Generator[TextIO, None, None]:
    """Close a private sibling before publishing a complete JSON document."""
    with _json_directory(root, output.parent, create=True) as fd:
        parent = output.parent.lstat() if fd is None else os.fstat(fd)
        name = output if fd is None else Path(output.name)
        staged = name.with_name(f".docgen-{secrets.token_hex(16)}.tmp")

        def opener(path: str, flags: int) -> int:
            return os.open(path, flags, 0o600, dir_fd=fd)

        created = None
        try:
            with open(staged, "x", encoding="utf-8", opener=opener) as stream:
                created = os.fstat(stream.fileno())
                yield stream

            with _json_directory(root, output.parent, create=False) as check:
                current = output.parent.lstat() if check is None else os.fstat(check)
                if not os.path.samestat(parent, current):
                    raise FileExistsError("Output directory changed during generation")
            ready = os.lstat(staged, dir_fd=fd)
            if not os.path.samestat(created, ready) or ready.st_nlink != 1:
                raise FileExistsError("Staged file changed during generation")

            if previous is None:
                # Never replace a late arrival, even when --overwrite was supplied.
                os.link(staged, name, src_dir_fd=fd, dst_dir_fd=fd)
            else:
                existing = os.lstat(name, dir_fd=fd)
                if (
                    _linked(existing)
                    or not stat.S_ISREG(existing.st_mode)
                    or existing.st_nlink != 1
                    or not os.path.samestat(previous, existing)
                    or existing.st_size != previous.st_size
                    or existing.st_mtime_ns != previous.st_mtime_ns
                    or existing.st_ctime_ns != previous.st_ctime_ns
                ):
                    raise FileExistsError("Destination changed during generation")
                os.replace(staged, name, src_dir_fd=fd, dst_dir_fd=fd)
                created = None
        finally:
            if created is not None:
                if os.path.samestat(created, os.lstat(staged, dir_fd=fd)):
                    os.unlink(staged, dir_fd=fd)


def _write_json_files(
    target: Path, files: list[Path], root: Path, *, overwrite: bool
) -> int:
    """Check the entire output layout before publishing the first file."""
    base = target if target.is_dir() else target.parent
    inputs = set()
    destinations = {}
    path = target
    try:
        for source in files:
            path = source
            entry = source.stat()
            if not stat.S_ISREG(entry.st_mode):
                raise ValueError("Expected a regular input file")
            inputs.add((entry.st_dev, entry.st_ino))
            relative = source.relative_to(base).with_name(f"{source.stem}.json")
            path = root / relative
            # Source and destination filesystems can differ in case sensitivity.
            key = Path(unicodedata.normalize("NFC", str(relative)).casefold())
            if key in destinations:
                raise ValueError("Multiple modules share this JSON path")
            destinations[key] = source, path

        plan = []
        for key, (source, path) in destinations.items():
            if any(parent in destinations for parent in key.parents):
                raise ValueError("A generated file would also be a directory")
            previous = _existing_json(root, path, inputs, overwrite=overwrite)
            plan.append((source, path, previous))

        for source, path, previous in plan:
            doc = _render_json(extract_module_info(source))
            with _stage_json(root, path, previous) as stream:
                stream.write(doc)
            print(f"   ✅ {source.name} → {path}")
    except (OSError, ValueError) as exc:
        print(f"Cannot generate JSON at {path}: {exc}", file=sys.stderr)
        return 1
    return 0


def main():
    # Auto-injected: Load configuration
    from pathlib import Path

    import yaml

    config_path = (
        Path(__file__).resolve().parent.parent.parent
        / "config"
        / "documentation"
        / "config.yaml"
    )
    if config_path.exists():
        with open(config_path) as f:
            yaml.safe_load(f) or {}
            print(
                "Loaded config from config/documentation/config.yaml", file=sys.stderr
            )

    parser = argparse.ArgumentParser(
        description="Generate documentation", allow_abbrev=False
    )
    parser.add_argument("path", nargs="?", help="Python file or directory")
    parser.add_argument("--output", "-o", default=None, help="Output directory")
    parser.add_argument(
        "--format", "-f", choices=["markdown", "json"], default="markdown"
    )
    parser.add_argument(
        "--list", "-l", action="store_true", help="List undocumented items"
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Refresh matching generated JSON documents in the output directory",
    )
    args = parser.parse_args()
    if args.overwrite and (
        not args.path or not args.output or args.format != "json" or args.list
    ):
        parser.error(
            "--overwrite requires PATH --format json --output DIR without --list"
        )

    if not args.path:
        print("📚 Documentation Generator\n")
        print("Usage:")
        print("  python doc_generator.py module.py")
        print("  python doc_generator.py src/ --output docs/")
        print("  python doc_generator.py module.py --list")
        return 0

    target = Path(args.path)
    if not target.exists():
        print(f"❌ Path not found: {args.path}")
        return 1

    files = [target] if target.is_file() else list(target.rglob("*.py"))
    files = [
        f for f in files if "__pycache__" not in str(f) and not f.name.startswith("_")
    ]

    print(f"📚 Generating docs for {len(files)} file(s)\n", file=sys.stderr)
    json_modules = []

    undocumented = []

    selected = sorted(files) if args.format == "json" else files[:20]
    if args.format == "json" and args.output and not args.list:
        return _write_json_files(
            target, selected, Path(args.output), overwrite=args.overwrite
        )
    for f in selected:
        info = extract_module_info(f)

        if args.list:
            if not info["docstring"]:
                undocumented.append(f"Module: {f.name}")
            for func in info["functions"]:
                if not func["docstring"] and not func["name"].startswith("_"):
                    undocumented.append(f"  Function: {f.name}:{func['name']}")
            for cls in info["classes"]:
                if not cls["docstring"]:
                    undocumented.append(f"  Class: {f.name}:{cls['name']}")
            continue

        if args.format == "json":
            json_modules.append(info)
            continue

        if args.output:
            out_dir = Path(args.output)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_file = out_dir / f"{f.stem}.md"
            out_file.write_text(generate_markdown(info), encoding="utf-8")
            print(f"   ✅ {f.name} → {out_file}")
        else:
            print(f"📄 {f.name}:")
            print(f"   Functions: {len(info['functions'])}")
            print(f"   Classes: {len(info['classes'])}")

    if args.format == "json" and not args.output and not args.list:
        result = json_modules[0] if target.is_file() and json_modules else json_modules
        print(json.dumps(result, indent=2, ensure_ascii=False))

    if args.list:
        if args.format == "json":
            print(json.dumps(undocumented, indent=2, ensure_ascii=False))
        elif undocumented:
            print(f"⚠️  Undocumented items ({len(undocumented)}):\n")
            for item in undocumented[:30]:
                print(f"   {item}")
        else:
            print("✅ All items documented")

    return 0


if __name__ == "__main__":
    sys.exit(main())
