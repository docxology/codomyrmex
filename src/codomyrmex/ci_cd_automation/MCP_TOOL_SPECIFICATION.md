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

**Description**: Discover and list configured CI/CD pipeline files (`*.yaml`, `*.yml`, `*.json`) in a workspace directory (and its `.pipelines` subdirectory when present).
**Category**: `ci_cd_automation`

**Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `workspace_dir` | `str \| None` | No | `None` | Workspace directory to scan for pipeline configuration files (defaults to current working directory). |

**Returns**: `dict[str, Any]`

- On success: `{"status": "success", "workspace_dir": <str>, "count": <int>, "pipelines": [{"name": <str>, "description": <str>, "status": <str>, "stages": <int>, "jobs": <int>, "config_path": <str>}, ...]}` (`pipelines` is `[]` when no pipeline configs exist).
- On error: `{"status": "error", "message": <str>, ...}` (for example, when `workspace_dir` does not exist).

---

### `pipeline_run`

**Description**: Load, validate, and optionally execute a named CI/CD pipeline from a YAML or JSON configuration file.
**Category**: `ci_cd_automation`

**Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `pipeline_name` | `str` | Yes | -- | Name of the pipeline defined in `config_path`. |
| `dry_run` | `bool` | No | `False` | When `True`, validates the configuration via `validate_pipeline_config()` without executing commands. |
| `config_path` | `str \| None` | No | `None` | Path to a YAML or JSON pipeline configuration file. Required; returns `status="error"` if omitted or missing. |

**Returns**: `dict[str, Any]`

- When `dry_run=True` and valid: `{"status": "success", "dry_run": True, "pipeline": <str>, "config_path": <str>, "valid": True, "stages": <int>, "jobs": <int>, "stage_names": [<str>, ...], "message": <str>}`.
- When `dry_run=False` and pipeline succeeds: `{"status": "success", "dry_run": False, "pipeline": <str>, "pipeline_status": "success", "config_path": <str>, "duration": <float>, "stages": [{"name": <str>, "status": <str>, "jobs": [{"name": <str>, "status": <str>, "output": <str>, "error": <str>}]}]}`.
- On missing config, validation failure, or failed pipeline execution: `{"status": "error", "pipeline": <str>, "message": <str>, ...}` (including `errors` on validation failure and `pipeline_status`/`stages` on execution failure).

---

### `build_status`

**Description**: Retrieve persisted health and status metrics for a named CI/CD pipeline via `monitor_pipeline_health()`.
**Category**: `ci_cd_automation`

**Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `pipeline_name` | `str` | No | `"build"` | Name of the pipeline to check. |
| `workspace_dir` | `str \| None` | No | `None` | Workspace directory containing persisted `pipeline_metrics/` records (defaults to current working directory). |

**Returns**: `dict[str, Any]`

- On success: `{"status": "success", "pipeline": <str>, "health": {"pipeline_name": <str>, "status": <str>, "last_execution": <str | None>, "success_rate": <float>, "average_duration": <float>, "active_executions": <int>, "recent_failures": [<dict>, ...]}}`.
- On error: `{"status": "error", "pipeline": <str>, "message": <str>}`.

## Integration Notes

- **Auto-discovered**: Yes (via `@mcp_tool` in `mcp_tools.py`)
- **Dependencies**: `PipelineManager`, `validate_pipeline_config`, `run_pipeline`, `monitor_pipeline_health`
- For Python API details, see `README.md` and `API_SPECIFICATION.md`.

## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../../docs/README.md)
- **Home**: [Root README](../../../README.md)
