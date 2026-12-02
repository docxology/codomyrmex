# CI/CD Automation - MCP Tool Specification

## Overview

This document defines the Model Context Protocol (MCP) tools exposed by the `ci_cd_automation` module in `mcp_tools.py` via the `@mcp_tool` decorator.

## Auto-Discovery

| Property | Value |
|----------|-------|
| Discovery method | `@mcp_tool` decorator scan |
| Category | `ci_cd_automation` |
| Source module | `codomyrmex.ci_cd_automation.mcp_tools` |
| PAI bridge | `src/codomyrmex/agents/pai/mcp/` |

## Tool Reference

### `pipeline_list`

**Description**: List operator-registered CI/CD pipelines from `CODOMYRMEX_MCP_PIPELINE_REGISTRY` and report whether each ID is explicitly authorized for non-dry-run execution via `CODOMYRMEX_MCP_ALLOWED_PIPELINES`. Does not accept caller-supplied filesystem paths or include `config_path` fields.
**Category**: `ci_cd_automation`

**Parameters**: None

**Returns**: `dict[str, Any]`

- On success: `{"status": "success", "registry_configured": <bool>, "count": <int>, "pipelines": [{"name": <str>, "description": <str>, "status": <str>, "stages": <int>, "jobs": <int>, "execution_authorized": <bool>}, ...]}` (`pipelines` is `[]` and `registry_configured` is `False` when no operator registry is configured).
- On invalid operator policy: `{"status": "error", "error_code": "PIPELINE_POLICY_INVALID", "message": <str>}`.

---

### `pipeline_run`

**Description**: Validate or execute an operator-registered CI/CD pipeline by ID (`destructive=True`). Caller-selected config paths are never accepted over MCP; arbitrary `config_path` execution stays strictly on the trusted local Python/CLI API (`run_pipeline` / `PipelineManager`). Non-dry-run execution is denied by default unless the host operator registers the pipeline in `CODOMYRMEX_MCP_PIPELINE_REGISTRY` and explicitly lists its exact ID in `CODOMYRMEX_MCP_ALLOWED_PIPELINES`.
**Category**: `ci_cd_automation`

**Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `pipeline_name` | `str` | Yes | -- | Canonical ID (`^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`, no `..`) of a pipeline registered in `CODOMYRMEX_MCP_PIPELINE_REGISTRY`. |
| `dry_run` | `bool` | No | `False` | When `True`, validates the operator-registered configuration via `validate_pipeline_config()` without executing stage commands. |

**Returns**: `dict[str, Any]`

- When `dry_run=True` and valid: `{"status": "success", "dry_run": True, "pipeline": <str>, "valid": True, "stages": <int>, "jobs": <int>, "stage_names": [<str>, ...], "message": <str>}`.
- When `dry_run=False`, explicitly authorized by the operator, and pipeline succeeds: `{"status": "success", "dry_run": False, "pipeline": <str>, "pipeline_status": "success", "duration": <float>, "stages": [{"name": <str>, "status": <str>, "jobs": [{"name": <str>, "status": <str>, "output": <str>, "error": <str>}]}]}`.
- On policy denial, unregistered pipeline, validation failure, or failed pipeline execution: `{"status": "error", "pipeline": <str>, "message": <str>, ...}` (including stable `error_code` values `PIPELINE_EXECUTION_DISABLED`, `PIPELINE_REGISTRY_DISABLED`, `PIPELINE_POLICY_INVALID`, or `PIPELINE_NOT_REGISTERED` mapped to `ACCESS_DENIED` by raw `MCPServer` dispatch, `errors` on validation failure, and `pipeline_status`/`stages` on execution failure).

---

### `build_status`

**Description**: Retrieve persisted health and status metrics for a named CI/CD pipeline via `monitor_pipeline_health()`, scoped to `CODOMYRMEX_MCP_PIPELINE_WORKSPACE` (or the server working directory when unset). Does not accept caller-supplied filesystem paths.
**Category**: `ci_cd_automation`

**Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `pipeline_name` | `str` | No | `"build"` | Canonical ID of the pipeline to check. |

**Returns**: `dict[str, Any]`

- On success: `{"status": "success", "pipeline": <str>, "health": {"pipeline_name": <str>, "status": <str>, "last_execution": <str | None>, "success_rate": <float>, "average_duration": <float>, "active_executions": <int>, "recent_failures": [<dict>, ...]}}`.
- On invalid pipeline ID or operator workspace configuration: `{"status": "error", "pipeline": <str>, "error_code": "PIPELINE_POLICY_INVALID", "message": <str>}`.

## Integration Notes

- **Auto-discovered**: Yes (via `@mcp_tool` in `mcp_tools.py`)
- **Operator environment controls**: `CODOMYRMEX_MCP_PIPELINE_REGISTRY` (absolute non-symlink JSON `{pipeline_id: abs_config_path}`), `CODOMYRMEX_MCP_ALLOWED_PIPELINES` (comma-separated exact pipeline IDs authorized for `dry_run=False`), `CODOMYRMEX_MCP_PIPELINE_WORKSPACE` (optional absolute non-symlink directory for persisted metrics/execution)
- **Operator boundary & output disclosure**: Keep `CODOMYRMEX_MCP_PIPELINE_REGISTRY`, registered pipeline configs, and all parent directories operator-owned, read-only to the MCP process, and outside MCP-writable workspaces (`O_NOFOLLOW` protects only the final component; files inside `CODOMYRMEX_MCP_PIPELINE_WORKSPACE` are rejected with `PIPELINE_POLICY_INVALID`). Unexpected internal exceptions return generic messages and omit `config_path`/`workspace_dir`, while authorized `pipeline_run` calls expose registered pipeline `job.output`/`job.error` (and validation messages) and `build_status` exposes persisted `recent_failures` messages.
- **Dependencies**: `PipelineManager`, `validate_pipeline_config`, `monitor_pipeline_health`
- For trusted local Python API details (including arbitrary `config_path` execution), see `README.md`, `SECURITY.md`, and `API_SPECIFICATION.md`.

## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../../docs/README.md)
- **Home**: [Root README](../../../README.md)
