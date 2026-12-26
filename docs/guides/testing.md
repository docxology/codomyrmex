# Testing — codomyrmex

## Main test command

```bash
uv run pytest tests/unit -q
```

The main CI workflow runs uv sync, Ruff, ty, architectural import checks, package build, dependency validation, and tests. The scoped Colony Kernel suite with branch coverage is `uv run pytest tests/unit/colony_kernel --cov=src/codomyrmex/colony_kernel --cov-branch --cov-fail-under=60`. The compliance job additionally runs the standard scripts and `tests/test_repository_standard.py`.

## Additional repository gates

```bash
uv run ruff check .
```

```bash
uv run ty check src/ scripts/ tests/
```

```bash
uv build
```


## Repository-standard test

`tests/test_repository_standard.py` reads real tracked files and verifies the
required standard surfaces, manuscript section contract (no unresolved
placeholders), version consistency across manifests/citation/changelog, and
README/CI/docs presence. Run it with:

```bash
python -m pytest --noconftest tests/test_repository_standard.py -q
```

CI in `.github/workflows/` invokes this test in a `compliance` job alongside
version, manuscript, and API-doc checks.
