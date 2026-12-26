# Guides (`docs/guides/`)

## Purpose

This directory contains task-oriented contributor guides for setup, testing,
manuscript rendering, and versioning/release steps.

## Key Files

- [README.md](README.md) — guide index.
- [getting-started.md](getting-started.md) — environment setup and first checks.
- [testing.md](testing.md) — test commands, repository gates, and CI.
- [manuscript-rendering.md](manuscript-rendering.md) — manuscript contract and rendering commands.
- [versioning-and-releases.md](versioning-and-releases.md) — version sources and release checklist.

## Dependencies

- `docs/verification.md` — canonical verification commands.
- `docs/repository-standard.md` — inherited docxology public-repository standard.
- Repository scripts under `scripts/` referenced by each guide.

## Development Guidelines

- Keep each guide focused on executable commands verified in this repository.
- Update guides when scripts, CI workflows, or version sources change.
- Use relative Markdown links to tracked files only.
- Do not paste machine-local absolute paths or secrets.
