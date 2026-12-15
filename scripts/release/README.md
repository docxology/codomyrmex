<!-- readme: curated -->

# release

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: August 2026

## Overview

`[project].version` in [pyproject.toml](../../pyproject.toml) is the package
source of truth. Use PEP 440 `YYYY.M.N`: UTC year, month without padding, and
an integer starting at zero each month. For example, `2026.12.9` advances to
`2026.12.10` in December and `2027.1.0` in January. The last legacy release
was `1.3.1`. Only version selection and release preflight use the clock.

## Prepare and check a change

1. With all release tags fetched, run `make version-next`. It proposes a
   candidate from the latest numeric package tag, not the unreleased checkout.
   It does not reserve a number. Incomplete serial sequences or noncanonical
   numeric tags block selection; reconcile release history before proceeding.
2. Use `uv version --no-sync 2026.12.0` with the chosen number to update
   package metadata and `uv.lock`. Refresh the editable example with
   `uv lock --project projects/test_project`. Update root `package.json` and
   `skill.json`, current project headers and the `## [2026.12.0]` release notes.
   Do not change an archived report, protocol, citation or component version.
3. Run `make version-check` for the lock and mirrors. With full Git tags,
   `uv run --locked python scripts/release/calver.py --release=2026.12.0`
   also checks the requested number against the current UTC month and last
   package tag. A delayed release crossing a month needs a new candidate.
4. As a non-root build user, run `uv sync --locked` to populate the cache,
   then `uv run --no-sync python scripts/release/verify_build.py --out-dir dist`
   with an empty destination. It checks both archives for local paths, builds
   and installs offline, and tests the wheel with locked runtime constraints
   in a fresh environment. Use a dedicated user home: common system paths
   such as `/root` also occur in source examples and fail the privacy check.

These commands do not create tags, publish packages or authorize a release.
See [consumer migration](../../docs/reference/migration-guide.md).

Agent-oriented inventory and contracts: [../../AGENTS.md](../../AGENTS.md).

## Directory Contents
- `calver.py` – Check package versions and propose the next number
- `verify_build.py` – Verify local distributions and base installation
- `PAI.md` – File
- `README.md` – File
- `SPEC.md` – File

## Navigation
- **Parent Directory**: [scripts](../README.md)
- **Project Root**: ../../README.md
## Maintenance Notes

- Keep this document synchronized with adjacent source files.
- Update sibling README, AGENTS, and SPEC documents together.
- Preserve working examples when changing public behavior.
- Prefer measured validation output over inferred status claims.
- Record any remaining gaps in TODO.md or the nearest planning document.
