"""Validate one local artifact, conversation or channel path component."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def valid_component(name: str) -> bool:
    return (
        isinstance(name, str)
        and bool(name.strip())
        and name not in {".", ".."}
        and not any(char in name for char in "/\\:\x00")
    )


def local_child(directory: Path, name: str, suffix: str = "") -> Path:
    """Return a direct child without following a child symlink."""
    if not valid_component(name):
        raise ValueError("Expected a single local name without path components")
    path = directory / f"{name}{suffix}"
    if path.is_symlink() or path.resolve().parent != directory.resolve():
        raise ValueError("Expected a direct, unlinked child of the storage directory")
    return path
