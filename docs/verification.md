# Verification — codomyrmex

These commands run from a clean checkout and prove the repository-standard and
repository-specific surfaces without network access (install the stack
dependencies first as described in the README or `docs/guides/getting-started.md`).

## Commands and what they prove

```bash
uv run pytest tests/unit -q
python scripts/check_versioning.py --root .
python scripts/render_manuscript.py --root . --validate-only
python scripts/build_api_docs.py --check
python -m pytest --noconftest tests/test_repository_standard.py -q
```

| Surface | Verified by |
| --- | --- |
| Repository tests | `uv run pytest tests/unit -q` |
| uv run ruff check . | Additional repository gate (see `docs/guides/testing.md`) |
| uv run ty check src/ scripts/ tests/ | Additional repository gate (see `docs/guides/testing.md`) |
| uv build | Additional repository gate (see `docs/guides/testing.md`) |
| Versioning | `python scripts/check_versioning.py --root .` — version matches `pyproject.toml`, `CITATION.cff`, `CHANGELOG.md`, manuscript `paper.version`, and package/workspace manifests where present |
| Manuscript sources | `python scripts/render_manuscript.py --root . --validate-only` — listed sections exist, are non-empty, and contain no unresolved `{{token}}`/`<<TOKEN>>` placeholders |
| Rendered manuscript check (optional offline render) | `python scripts/render_manuscript.py --root . --formats md,html` then `python scripts/render_manuscript.py --root . --check` — outputs match `output/manuscript/render_manifest.json` digests |
| API docs | `python scripts/build_api_docs.py --check` compares `docs/api/index.md` with generator output |
| Repository-standard tests | `python -m pytest --noconftest tests/test_repository_standard.py -q` — required files, docs layout, README surfaces, manuscript contract, version alignment, and CI workflow presence |
| External compliance audit | `python scripts/check_compliance.py --root <repo>` from `docxology/template_docxology_public` — all required checks of the docxology public-repository standard |

The main CI workflow runs uv sync, Ruff, ty, architectural import checks, package build, dependency validation, and tests. The scoped Colony Kernel suite with branch coverage is `uv run pytest tests/unit/colony_kernel --cov=src/codomyrmex/colony_kernel --cov-branch --cov-fail-under=60`. The compliance job additionally runs the standard scripts and `tests/test_repository_standard.py`.

CI runs the commands above in `.github/workflows/`.

## Expected results

Version 2026.12.0 (UTC CalVer) is consistent across `pyproject.toml`, `CITATION.cff`, `docs/manuscript/config.yaml`, `package.json`, and the newest `CHANGELOG.md` release heading. The manuscript validator reports all checks passing;
the repository-standard tests pass; the repository's own test suite passes as
recorded in its CI or local run. Do not hand-edit generated artifacts such as
`docs/api/index.md` or `output/manuscript/render_manifest.json`.
