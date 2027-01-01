# Mock Usage Audit Report (historical)

**Date**: February 2026
**Policy**: [Zero-Mock Policy](../../tests/RUNNING_TESTS.md#zero-mock-policy)

## Overview

This report records the February audit. Its findings and remediation totals
describe the files reviewed at that time. See [Verification](#verification)
for the current policy and reproducible checks.

## Findings recorded in February

The original report identified these files for review. Its classifications
apply to that audit only. The current policy prohibits mock libraries even
when a test needs to isolate an external service.

### Critical Core Modules (High Priority Review)

- `tests/unit/orchestrator/test_orchestrator.py`: Used `AsyncMock`, `MagicMock`. (Core logic should not be mocked)
- `tests/unit/orchestrator/test_integration.py`: Used `AsyncMock`, `MagicMock`.
- `tests/unit/coding/test_debugging.py`: Used `MagicMock`.
- `tests/unit/concurrency/test_concurrency.py`: Used `MagicMock`.

### IDE & Tooling

- `tests/unit/ide/test_ide.py`: Used `patch`.
- `tests/unit/website/unit/test_generator.py`: Used `Mock`, `patch`.
- `tests/unit/website/unit/test_server.py`: Used `Mock`, `patch`.

### Agents (Likely External APIs)

- `tests/unit/agents/gemini/test_gemini_api.py`: Used `MagicMock` and `patch`.
- `tests/unit/agents/test_git_agent.py`: Used `MagicMock`, `patch`.
- `tests/unit/agents/test_core_agents.py`: Used `MagicMock`.
- `tests/unit/agents/test_cli_configurations.py`: Used `patch`.
- `tests/unit/agents/generic/test_api_agent_base.py`: Used `Mock`.

### Cloud & Infrastructure (Likely External APIs)

- `tests/unit/cloud/test_infomaniak_auth.py`: Used `MagicMock`, `patch`.
- `tests/unit/cloud/test_infomaniak_compute.py`: Used `MagicMock`, `patch`.
- `tests/unit/cloud/test_infomaniak_object_storage.py`: Used `MagicMock`, `mock_open`, `patch`.
- `tests/unit/cloud/*.py`: Widespread mock usage in the original audit.

### Git & VCS

- `tests/unit/git_operations/test_repository_manager.py`: Used `MagicMock`, `patch`.
- `tests/unit/git_operations/api/test_github_issues.py`: Used `patch`.

### Other Modules

- `tests/unit/metrics/test_metrics.py`
- `tests/unit/llm/test_llm.py`
- `tests/unit/networking/test_networking.py`
- `tests/unit/tree_sitter/test_tree_sitter.py`
- `tests/unit/documents/unit/core/test_document_*.py` (@patch usage)

## Historical action plan

1. **Freeze**: No new tests may use mocks for internal logic.
2. **Refactor**: Prioritize refactoring `orchestrator` and `concurrency` tests to use real instances.
3. **Validate**: Ensure Cloud and Agent mocks are strictly limited to the network boundary layer.

## Sprint 8 remediation notes from February 26, 2026

The original report listed the following changes. These historical totals
have no per-file verification receipt here. Use the checks below to assess
the current checkout.

- 16 silent `except: pass` blocks replaced with explicit `log + raise`
- 4 stub fallback classes replaced with `ImportError`
- 8 test files converted from `monkeypatch` to explicit `os.environ`/`os.chdir`
- 3 hardcoded URLs moved to `os.getenv()` with centralized defaults
- 6 stub functions raised to `NotImplementedError`
- 3 `Mock*` class renames to `Test*` for naming clarity

## Verification

The [testing strategy](../development/testing-strategy.md#zero-mock-policy-clarified)
requires real core logic and allows narrowly scoped, documented substitutes
for unavailable external services. The [policy test](../../tests/unit/test_zero_mock_policy.py)
checks imports and limits selected legacy patterns. Passing that test does
not certify every test or prove the absence of doubles.

Run these checks from the repository root to review the current checkout.

```bash
uv run --locked pytest -q tests/unit/test_zero_mock_policy.py
git grep -nE 'unittest[.]mock|MagicMock|pytest[-_]mock' -- tests/
```

Review each match in context. The search also finds documentation, examples
and the policy test itself, and it cannot identify every custom test double.

The [coverage configuration](../../pyproject.toml) requires 60% for the
coverage run (`make test`). Plain pytest runs omit coverage by default.
See the [inventory](../reference/inventory.md) for a dated collection count
and the exact dependency profile needed to reproduce it.
