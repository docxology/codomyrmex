# Release notes (`docs/releases/`)

## Purpose

This directory records per-version release notes for `codomyrmex` using the
UTC calendar version scheme (`YYYY.MM.DD` / `YYYY.MM`).

## Key Files

- [README.md](README.md) — release-notes index.
- [v2026.12.0.md](v2026.12.0.md) — notes for the current package release.

## Dependencies

- [`../../CHANGELOG.md`](../../CHANGELOG.md) — Keep a Changelog release history.
- `scripts/release/calver.py` — calendar-version and metadata mirror check.
- `CITATION.cff` and `pyproject.toml` — declared version sources.

## Development Guidelines

- Add `v<version>.md` with validation evidence when cutting a release.
- Keep release notes consistent with the newest `CHANGELOG.md` heading.
- Never move or delete tags, and never bypass failing release gates.
- Use relative links to tracked files only.
