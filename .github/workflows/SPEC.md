<!-- markdownlint-disable MD060 -->

# .github/workflows — Specification

**Status**: Active | **Last Updated**: July 2026

## Design Principles

1. **Deny-all permissions by default**: `permissions: {}` at top level; jobs grant only what they need
2. **Reproducible builds**: `uv.lock` pinned; `setup-uv@v7` pinned to stable major
3. **Fast feedback**: cache restore before `uv sync`; `fail-fast: false` on matrices
4. **Security coverage**: SAST (bandit, semgrep), SCA (safety scan), secrets (trufflehog)
5. **Observability**: all workflow runs update the status dashboard

## Workflow Contracts

### ci.yml

- Triggers: push/PR to `main`, `develop`
- Gates: Ruff, Ruff format, `ty`, import layering, dependency validation, package build,
  documentation contracts, scoped Bandit, the 60% coverage floor, and offline research
  provenance tests on Python 3.11. The complete unit/integration suite runs on
  Ubuntu and macOS; a named, blocking Windows portability contract covers native
  locking, process isolation, environment, filesystem, operating-system,
  terminal, structure, and real temporary-Git workflows. Live-provider and
  benchmark lanes are explicitly opt-in.
- Artifacts: coverage.xml, junit-*.xml
- Codecov upload: `codecov/codecov-action@v7` with `token: ${{ secrets.CODECOV_TOKEN }}`

### documentation.yml

Check the rendered candidate against the isolated protected base **and** the
nearest authenticated first-parent Pages publication. A PR uses its base SHA;
a `main` push uses the previous SHA, not the newly merged source. The isolated
job may read the protected repository but never the candidate workspace or
artifacts. Policy comes from that same protected SHA. Both verified comparisons
are required for the [Pages status and deployment gate](../../docs/development/documentation.md#github-pages-regression-checks).

### security.yml

- Triggers: daily schedule + push to `main`/`develop` when `pyproject.toml` or `uv.lock` changes
- Scans: bandit (SAST), safety scan (SCA), semgrep (SAST), trufflehog (secrets), license check
- Auto-PR: opens PR for dependency updates via `peter-evans/create-pull-request@v8`
- TruffleHog scan range: push → `event.before`..`sha`; PR → base.sha..head.sha

### release.yml

- Triggers: `v*.*.*` tag push or explicit dispatch. Require the exact UTC CalVer
  in `pyproject.toml`, matching current metadata and changelog, and the next
  monthly serial from Git history. Draft notes use the project version too.
- Flow: quality gate → inspect and install one wheel/sdist pair → GitHub
  Release → PyPI or TestPyPI → verify installation. No source or documentation
  rewrites. The stable and test publication environments remain separate.

### benchmarks.yml

- Triggers: push to `main` + weekly schedule
- Baselines stored as workflow artifacts for regression comparison

## Action Version Policy

| Action | Version | Notes |
|--------|---------|-------|
| `astral-sh/setup-uv` | `@v7` | All UV installations; version from `UV_VERSION` |
| `actions/checkout` | `@v7` | Standard across all jobs |
| `codecov/codecov-action` | `@v7` | Token in `with:`, not `env:` |
| `peter-evans/create-pull-request` | `@v8` | For automated dependency PRs |
| `actions/setup-python` | `@v7` | Jobs needing an exact interpreter (integration, docs deploy, release, SBOM, Lighthouse) |
