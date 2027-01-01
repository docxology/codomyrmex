"""Deterministic Markdown discovery for the checkout documentation audits."""

import os
from pathlib import Path


def discover_markdown(
    root: Path, *, navigation: bool = False, errors: list[str] | None = None
) -> list[Path]:
    """Report inaccessible directories relative to root, or raise if unhandled.

    Navigation checks include hidden project folders such as .github. The
    docs-only checks skip hidden folders and include all Markdown filenames.
    """

    def on_error(error: OSError) -> None:
        if errors is None:
            raise error
        path = Path(error.filename) if error.filename else root
        errors.append(path.relative_to(root).as_posix())

    files: list[Path] = []
    for directory, dirs, names in os.walk(root, onerror=on_error):
        if navigation:
            dirs[:] = sorted(
                d
                for d in dirs
                if d not in {".git", "node_modules"} and not d.startswith(".venv")
            )
            names = [name for name in names if name in {"AGENTS.md", "README.md"}]
        else:
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            names = [name for name in names if name.endswith(".md")]
        files.extend(Path(directory) / name for name in names)
    return sorted(files)
