# Resolved manuscript sections (`docs/manuscript/resolved/`)

## Purpose

This directory contains the token-free hydrated mirror of the manuscript
sections for the repository-standard renderer. The top-level template sources
remain authoritative and are hydrated by the manuscript variable script.

## Key Files

- [README.md](README.md) — mirror purpose and regeneration workflow.
- `00_abstract.md` through `99_references.md` — hydrated section snapshots listed in `../config.yaml`.
- [`../config.yaml`](../config.yaml) — ordered `files` list and manuscript metadata.

## Dependencies

- `scripts/z_generate_manuscript_variables.py` — computes variables and hydrates sections.
- `src/codomyrmex/manuscript/variables.py` — token computation and contract validation.
- `docs/guides/manuscript-rendering.md` — validation and offline render guide.

## Development Guidelines

- Never hand-edit files in this directory; regenerate them from the manuscript pipeline.
- Keep the mirror in sync with the top-level section sources.
- Verify with `python scripts/render_manuscript.py --root . --validate-only`.
- Do not introduce unresolved template placeholders or secrets.
