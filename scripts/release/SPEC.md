# SPEC — scripts/release


**Version**: v1.3.0 | **Status**: Active | **Last Updated**: August 2026

## Purpose
`calver.py` checks the package identity, prints the next calendar version
with `--next`, or validates a release candidate with `--release VERSION`.
`verify_build.py` accepts an empty `--out-dir` and optional expected `--version`.
Any metadata, build, installation or CLI mismatch must fail before publication.

## Scope
- Library behavior is specified under `src/codomyrmex/release/` and `docs/modules/release/`.

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../README.md)
## Maintenance Notes

- Keep this document synchronized with adjacent source files.
- Update sibling README, AGENTS, and SPEC documents together.
- Preserve working examples when changing public behavior.
- Prefer measured validation output over inferred status claims.
- Record any remaining gaps in TODO.md or the nearest planning document.
