# Health - Technical Specification

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: May 2026

## Overview

Two-part framework: `HealthChecker` for on-demand system health probes with aggregated reporting, and `MaintenanceScheduler` for recurring task execution with priority ordering and retry logic.

## Key Classes

### `HealthChecker` (health_check.py)

| Method | Parameters | Returns |
| --- | --- | --- |
| `register` | `check: HealthCheck` | `None` |
| `unregister` | `name: str` | `bool` |
| `run` | `name: str` | `HealthCheckResult` |
| `run_all` | none | `AggregateHealthReport` |
| `last_result` | `name: str` | `HealthCheckResult \ None` |
| `summary_text` | `report: AggregateHealthReport` | `str` (multi-line summary) |
| `clear` | none | `None` |

Property: `check_count -> int`.

`AggregateHealthReport` fields: `overall_status`, `checks` (list), `total_duration_ms`, `healthy_count`, `degraded_count`, `unhealthy_count`.

A failed or timed-out check is counted as unhealthy. A critical failure makes the overall report unhealthy. Otherwise, failures and degraded checks make the report degraded. Healthy results take precedence over unknown results.

### `MaintenanceScheduler` (scheduler.py)

| Method | Parameters | Returns |
| --- | --- | --- |
| `register` | `task: MaintenanceTask` | `None` |
| `unregister` | `name: str` | `bool` |
| `get_task` | `name: str` | `MaintenanceTask \ None` |
| `list_tasks` | none | `list[MaintenanceTask]` (sorted by priority) |
| `get_due_tasks` | `now: float` | `list[MaintenanceTask]` |
| `execute` | `name: str` | `TaskResult` |
| `history` | `limit: int = 50` | `list[TaskResult]` (most recent first) |
| `clear_history` | none | `None` |

Property: `task_count -> int`.

On an action exception, `execute()` waits `retry_delay_seconds` before each retry, up to `max_retries` retries. It records the final result, completion time, and run count.

Checks and actions run in daemon threads with a maximum wait of `timeout_ms` and `timeout_seconds` respectively. A deadline failure returns immediately without retrying. Python cannot cancel a running callback safely. The runner rejects overlapping calls for the same name until that callback exits. Callbacks should also bound their own I/O.

## Dependencies

- The private `_deadline` runner uses standard-library threads, futures, and context variables.
- **External**: `time`, `collections.abc`, `dataclasses`, `enum`

## Constraints

- All data is in-memory only -- no persistence across process restarts.
- `run_on_startup` tasks execute on first `get_due_tasks()` call when `last_run == 0.0`.
- Exception in a health check function results in UNHEALTHY status (not propagated).

## Error Handling

| Error | Trigger |
| --- | --- |
| `KeyError` | `run()` or `execute()` called with unregistered name |
| Exception capture | Health check exceptions caught and returned as UNHEALTHY result |

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../../../README.md)
