<!-- markdownlint-disable MD060 -->

# .github/workflows — AI Agent Guide

**Status**: Active | **Last Updated**: July 2026

## Purpose

GitHub Actions workflow definitions for CI/CD, security, multi-agent infrastructure,
documentation, benchmarks, PR automation, and repository maintenance. 37 workflows total.

## Workflow Inventory

### Core CI/CD

| File | Trigger | Key Jobs |
|------|---------|----------|
| `ci.yml` | push/PR main,develop | lint, `coverage-gate`, Unix full-suite matrix, Windows portability matrix, build |
| `pre-commit.yml` | push/PR | pre-commit, commit-message-check and repository consistency checks |
| `security.yml` | schedule daily + push | dependency-scan, bandit, semgrep, codeql, trufflehog |
| `release.yml` | tag `v*.*.*` or manual | Check UTC CalVer and docs before quality gate (60% coverage), verified build and publication |

### Agent & PR Infrastructure

| File | Trigger | Purpose |
|------|---------|---------|
| `auto-merge.yml` | check_suite, label | Squash-merge PRs a reviewer labelled `auto-merge` once every check passes (never applied by automation) |
| `pr-labeler.yml` | PR opened/sync | Auto-label by paths, branch, size, module |
| `pr-title-check.yml` | PR open/edit/sync | Enforce Semantic/Conventional Commits for PR titles |
| `auto-assign.yml` | PR opened | Auto-assign PR creator as assignee |
| `pr-conflict-check.yml` | push main, every 6h | Detect + label conflicting PRs |
| `pr-linter-comments.yml`| PR opened/sync | Post inline Ruff linter comments on changed files |
| `pr-coverage-comment.yml`| CI complete | Post coverage delta and missing test lines |
| `agent-welcome.yml` | PR opened | Agent-specific welcome message + checklist |
| `agent-metrics.yml` | weekly Monday | Agent PR/issue/workflow health dashboard |
| `jules-dispatch.yml` | workflow_dispatch | Batch create Jules task issues |

### Community & Release Automation

| File | Trigger | Purpose |
|------|---------|---------|
| `first-interaction.yml` | Issue/PR opened | Greet first-time contributors with helpful links |
| `first-pr-merged.yml` | PR closed (merged) | Post congratulatory welcome on first merged PR |
| `release-drafter.yml` | push main | Auto-draft release notes based on PR labels |

### Documentation

| File | Trigger | Purpose |
|------|---------|---------|
| `documentation.yml` | documentation and build inputs, manual | Check both the isolated base and authenticated publication; deploy Pages only on a green main push |
| `documentation-validation.yml` | PR + weekly | Link check, structure validation |
| `docs-deploy.yml` | tag `v*`, manual | Strict MkDocs build only, no publication: GitHub Pages belongs to `documentation.yml`. `make docs-check` runs the same `mkdocs build --strict` on PRs |

### Repository Health

| File | Trigger | Purpose |
|------|---------|---------|
| `code-health.yml` | push main, weekly Sunday | Coverage trends, ruff stats |
| `benchmarks.yml` | push main, weekly Wed | Performance regression tracking |
| `maintenance.yml` | weekly Sunday | Stale issues/PRs, artifact cleanup |
| `cleanup-branches.yml` | weekly | Delete merged + stale branches |
| `lock-threads.yml` | weekly Sunday | Lock 90d issues, 60d PRs |

### Orchestration

| File | Trigger | Purpose |
|------|---------|---------|
| `workflow-coordinator.yml` | push/PR | Smart path-based triggering |
| `workflow-status.yml` | workflow_run | Status dashboard |

### Gemini AI

| File | Trigger | Purpose |
|------|---------|---------|
| `gemini-dispatch.yml` | various | Route `@gemini-cli` commands |
| `gemini-review.yml` | PR opened | AI code review |
| `gemini-triage.yml` | issue opened | AI issue triage |
| `gemini-scheduled-triage.yml` | weekly | Batch triage unlabeled issues |
| `gemini-invoke.yml` | manual dispatch | On-demand Gemini analysis |

## Critical Design Decisions

- Workflows declare a top-level `permissions:` block. 31 of 37 do today (12 of them `permissions: {}`); the 6 without one inherit the repository default and need a block.
- `astral-sh/setup-uv` is the standard for all UV installations, pinned by full commit SHA with the release named in a trailing comment.
- CI runs Ubuntu/Python 3.11 plus Windows/Python 3.11 on PRs. Main pushes run
  the full suite on Ubuntu and macOS across Python 3.11–3.14, plus the blocking
  Windows portability contract across Python 3.11–3.13.
- Ruff, ty, import layering, package build, dependency validation, and the
  primary test/coverage gates are authoritative. Optional PR commentary and
  benchmark/health reporting jobs remain informational.
- Documented coverage floor is **60%** (`fail_under` in `pyproject.toml`). The
  Unix unit matrix and **`coverage-gate`** jobs pass `--cov-fail-under=60` and
  fail on breach. The Windows portability matrix is a scoped platform contract,
  so it emits JUnit evidence without pretending to measure repository-wide
  coverage. `release.yml` uses `--cov-fail-under=60`. Default local
  `uv run pytest` omits `--cov` for speed.
- Jules PRs are exempt from stale closure (90d stale, 14d close)

## AI Agent Guidelines

### Safe to Read

- Any workflow file to understand triggers, jobs, and permissions
- `yamllint` output to check syntax before suggesting edits

### Before Modifying Any Workflow

1. Read the full workflow file
2. Preserve all `permissions:` blocks
3. Keep the Windows portability paths explicit and use cross-platform commands
   (or declare `shell: bash` when Bash syntax is unavoidable)
4. Verify action versions don't change interface
5. Stage changes on a feature branch, not directly on main

### Common Patterns

- `uv sync --locked --group docs --all-extras --dev` installs the locked test profile;
  the explicit `docs` group is required because documentation-hook tests import MkDocs.
- `if: always()` is limited to report/status jobs; required checks must preserve
  the underlying failure result and be enforced by their final status job.
- `if: always()` on summary jobs ensures they run after failures
- `continue-on-error: true` on lint/format steps for agent flexibility

## Currency and supply chain

Account rules CUR-1..CUR-16 are authoritative for this repository; where this
file and those rules disagree, the rules win.
