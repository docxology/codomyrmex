#!/usr/bin/env python3
"""Repair single-line Markdown files written with literal newline escapes."""

from pathlib import Path

if __package__:
    from ._repair import directories, eligible, options
else:
    from _repair import directories, eligible, options


def fix_newlines(directory, *, apply: bool = True):
    """Preserve multiline documents, including escapes in code examples."""
    root = Path(directory)
    for parent, files in directories(root):
        for name in files:
            path = parent / name
            if path.suffix != ".md" or not eligible(path):
                continue
            text = path.read_text(encoding="utf-8")
            if "\\n" not in text or "\n" in text.rstrip("\n"):
                continue
            print(path.relative_to(root))
            if apply:
                path.write_text(text.replace("\\n", "\n"), encoding="utf-8")


if __name__ == "__main__":
    args = options(__doc__)
    fix_newlines(args.repo_root, apply=args.apply)
