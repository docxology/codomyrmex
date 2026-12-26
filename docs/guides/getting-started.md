# Getting started — codomyrmex

Python >= 3.11.5 and uv; run `uv sync --locked --all-extras --dev` to install the locked environment (the repository CI runs full lint, type, architecture, build, and test gates).

## Repository layout

- `docs/` — documentation, guides, manuscript, API notes, release notes
- `tests/` — test suite
- `.github/workflows/` — continuous integration
- stack manifest: `pyproject.toml`, `package.json`

## First checks

```bash
uv run pytest tests/unit -q
python scripts/check_versioning.py --root .
python scripts/render_manuscript.py --root . --validate-only
```

See [../verification.md](../verification.md) for what each command proves and
[../repository-standard.md](../repository-standard.md) for the standard.
