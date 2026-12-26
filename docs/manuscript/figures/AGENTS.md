# Manuscript figures (`docs/manuscript/figures/`)

## Purpose

This directory holds canonical figure assets or figure guidance for the
Codomyrmex manuscript. Rendered proofs and generated figure copies belong under
`output/` and are regenerated from their producers.

## Key Files

- [README.md](README.md) — figure guidance and current figure inventory.
- [`../config.yaml`](../config.yaml) — figure metadata and cover configuration.
- [`../../manuscript/README.md`](../../manuscript/README.md) — manuscript build and render instructions.

## Dependencies

- `scripts/generate_manuscript_figures.py` — deterministic figure generation entry point.
- `src/codomyrmex/manuscript/figures/` — figure builder modules.
- `scripts/validate_manuscript_integrity.py` — manuscript evidence and render checks.

## Development Guidelines

- Never hand-edit generated figure outputs; regenerate them from scripts.
- Keep figure captions, alt text, and registries in sync with the manuscript config.
- Validate manuscript sources with `docs/verification.md` commands before commit.
- Use relative links to tracked files only.
