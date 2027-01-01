# Workflows

## Overview

GitHub Actions workflow definitions for Codomyrmex.

**Status**: Active
**Last Updated**: December 2026

## Workflow inventory audit (2026-12-31 read-only Actions survey)

The 2026-12-31 Actions survey observed 37 custom workflow files in this
directory. GitHub reported 8 as active and 29 as `disabled_manually`.
Repository-file changes cannot re-enable a manually disabled workflow; a
maintainer must change that state deliberately in GitHub Actions settings
(or delete the workflow file once the workflow is retired).

### Active workflows (8)

- `ci.yml` — fast PR/push lane plus nightly/dispatch cross-platform matrix
- `dependency-review.yml`
- `documentation-validation.yml`
- `documentation.yml`
- `pre-commit.yml`
- `release.yml`
- `sbom.yml`
- `security.yml`

### Manually disabled workflows (29)

`agent-metrics.yml`, `agent-welcome.yml`, `auto-assign.yml`, `auto-merge.yml`,
`benchmarks.yml`, `ci-integration.yml`, `cleanup-branches.yml`,
`code-health.yml`, `docs-deploy.yml`, `duplicate-pr-sentinel.yml`,
`first-interaction.yml`, `first-pr-merged.yml`, `gemini-dispatch.yml`,
`gemini-invoke.yml`, `gemini-review.yml`, `gemini-scheduled-triage.yml`,
`gemini-triage.yml`, `jules-dispatch.yml`, `lighthouse-ci.yml`,
`lock-threads.yml`, `maintenance.yml`, `pr-conflict-check.yml`,
`pr-coverage-comment.yml`, `pr-labeler.yml`, `pr-linter-comments.yml`,
`pr-title-check.yml`, `release-drafter.yml`, `workflow-coordinator.yml`,
`workflow-status.yml`.

### Cost and safety notes

- `ci.yml` keeps the PR/push fast lane (`coverage-gate`, Windows portability,
  lint, security, docs) and moves the 2-OS × Python 3.11–3.14 `test-matrix` to
  nightly `schedule` and `workflow_dispatch` so superseded PR pushes cancel and
  heavy matrix runs happen once nightly.
- `ci-integration.yml` and `benchmarks.yml` declare workflow-level concurrency,
  uv caching where applicable, and job-level timeouts; `benchmarks.yml` no
  longer runs on pull requests.
- Re-enabling any disabled workflow should be done one workflow at a time after
  confirming its commands and required secrets still work; prefer deleting
  retired workflow files rather than leaving permanently disabled records.
