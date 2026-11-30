# AGENTS.md — `codomyrmex/tests/support`

## Purpose

Shared test-support helpers for the top-level `tests/` suite.

## Layout

- `repo_paths.py` — canonical path constants (`REPO_ROOT`, `SRC_ROOT`, `PACKAGE_ROOT`) for locating the repo and `src/codomyrmex/` from tests.
- `permissions.py` — `RUNNING_AS_ROOT` and the `requires_permission_enforcement` skip marker for tests that rely on chmod denying access.
- `isolated_git.py` — `isolated_git_repo(tmp_path, monkeypatch)` creates a one-commit repository, chdirs into it and points `HOME`/`USERPROFILE` at `tmp_path`; use it for anything that runs `git worktree`/`git branch` so tests never touch the developer's clone.
- `git_temp_repository.py` — `initialize_repository(path, root=tmp_path)` initialises a throwaway repository and writes the test identity into **its own** `.git/config`; `assert_contained(path, root)` refuses a target outside the test's own tree. Use it instead of a session-wide commit identity, which reaches every Git process the suite starts. Fixtures use `create_repository(...)`, which raises `TemporaryRepositoryError` when the path is not its own repository instead of returning `False`. `isolate_from_parent_repositories(*roots)` extends `GIT_CEILING_DIRECTORIES`; the root conftest calls it for the temp dir and pytest's base temp, and its `git_init_creates_repository` session fixture uses `probe_git_init`.
- `event_loop.py` — `ensure_current_event_loop()` for the session bootstrap loop; probes Python 3.12–3.14 consistently without leaking `DeprecationWarning` into pytest's configure-time warning filters.
- `figures.py` — `close_loaded_figures()`; the root `isolate_matplotlib_figures` autouse fixture uses it around every test. Do not add per-directory copies.

## Gotchas

- Import path helpers belong here, not duplicated in individual test modules.
