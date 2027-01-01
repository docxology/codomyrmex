"""Shared scope and preview handling for legacy Markdown repairs."""

from __future__ import annotations

import argparse
import os
from collections.abc import Iterator
from pathlib import Path

_SKIP = {"__pycache__", "build", "dist", "node_modules", "output", "vendor", "venv"}
_GENERATED = {
    Path("docs/manuscript"),
    Path("docs/modules"),
    Path("src/codomyrmex/documentation/docs"),
}


def options(description: str, *, default: Path | None = None) -> argparse.Namespace:
    """Require callers to choose preview or mutation explicitly."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--repo-root", type=Path, default=default or Path.cwd())
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="List proposed changes")
    mode.add_argument("--apply", action="store_true", help="Write reviewed repairs")
    args = parser.parse_args()
    if not args.repo_root.is_dir():
        parser.error("--repo-root must be a directory")
    return args


def directories(
    root: Path,
    *,
    within: Path = Path("."),
    max_depth: int | None = None,
    skip: tuple[str, ...] = (),
) -> Iterator[tuple[Path, list[str]]]:
    """Walk first-party folders without crossing generated or nested workspaces."""
    excluded = set(_GENERATED)
    manifest = root / ".gitmodules"
    if manifest.is_file():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "path":
                excluded.add(Path(value.strip()))

    def fail(error: OSError) -> None:
        raise error

    def allowed(path: Path) -> bool:
        relative = path.relative_to(root)
        return (
            not path.name.startswith(".")
            and path.name not in _SKIP
            and path.name not in skip
            and relative not in excluded
            and not path.is_symlink()
            and not (path / ".git").exists()
        )

    start = root
    for part in within.parts:
        start = start / part
        if not allowed(start):
            return
    for current, names, files in os.walk(start, onerror=fail):
        parent = Path(current)
        if max_depth is not None and len(parent.relative_to(start).parts) >= max_depth:
            names.clear()
        else:
            names[:] = sorted(name for name in names if allowed(parent / name))
        yield parent, sorted(files)


def eligible(path: Path) -> bool:
    """Preserve links and curated documentation."""
    if path.is_symlink():
        return False
    if not path.exists():
        return True
    with path.open(encoding="utf-8") as stream:
        head = stream.read(1024)
    return (
        "<!-- agents: curated -->" not in head
        and "<!-- readme: curated -->" not in head
    )
