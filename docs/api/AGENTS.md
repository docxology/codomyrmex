# API reference (`docs/api/`)

## Purpose

This directory holds the generated public API index for the `codomyrmex`
package plus the human overview of generator and reference entry points.

## Key Files

- [README.md](README.md) — API reference overview and command reference.
- [index.md](index.md) — generated AST index of modules, functions, classes, and methods.
- [AGENTS.md](AGENTS.md) — rules for editing this directory.

## Dependencies

- `scripts/build_api_docs.py` — AST-based generator; writes and verifies `index.md`.
- `src/codomyrmex/` — package source inspected by the generator.
- `pyproject.toml` — version and project metadata read by the generator.

## Development Guidelines

- Never hand-edit `docs/api/index.md`; regenerate it with
  `python scripts/build_api_docs.py --write`.
- Verify freshness with `python scripts/build_api_docs.py --check` before
  committing.
- Keep `README.md` links relative and pointing at tracked files.
- Keep API examples grounded in real module signatures and docstrings.
