"""MCP tools for the ci_cd_automation module.

MCP pipeline tools never accept caller-supplied filesystem paths. Arbitrary
``config_path`` execution remains strictly on the trusted local Python/CLI API
(``run_pipeline`` / ``PipelineManager``). MCP ``pipeline_run`` resolves only
operator-registered pipeline IDs from ``CODOMYRMEX_MCP_PIPELINE_REGISTRY`` and
denies non-dry-run execution by default unless the exact pipeline ID is
explicitly enabled in ``CODOMYRMEX_MCP_ALLOWED_PIPELINES``.

Security notes:
- ``O_NOFOLLOW`` protects only the final path component; operators must keep
  the registry file, all registered pipeline configs, and all of their parent
  directories operator-owned, read-only to the MCP process, and strictly
  outside any MCP-writable workspace. When ``CODOMYRMEX_MCP_PIPELINE_WORKSPACE``
  is configured, registry and config files residing inside it are refused.
- MCP responses omit ``config_path`` / ``workspace_dir`` and replace unexpected
  internal exceptions with generic messages (details are logged server-side).
  Authorized ``pipeline_run`` calls intentionally return registered pipeline
  ``job.output`` / ``job.error`` and validation messages, and ``build_status``
  returns persisted ``recent_failures`` messages.
"""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path
from typing import Any, Final, Literal

import yaml

from codomyrmex.logging_monitoring import get_logger
from codomyrmex.model_context_protocol.decorators import mcp_tool

logger = get_logger(__name__)

PIPELINE_REGISTRY_ENV: Final = "CODOMYRMEX_MCP_PIPELINE_REGISTRY"
PIPELINE_EXECUTION_ALLOWLIST_ENV: Final = "CODOMYRMEX_MCP_ALLOWED_PIPELINES"
PIPELINE_WORKSPACE_ENV: Final = "CODOMYRMEX_MCP_PIPELINE_WORKSPACE"

MAX_ENV_VALUE_LEN: Final = 1024
MAX_REGISTRY_BYTES: Final = 65_536
MAX_CONFIG_BYTES: Final = 262_144

_PIPELINE_ID_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ALLOWED_CONFIG_SUFFIXES: Final = frozenset({".yaml", ".yml", ".json"})

PipelinePolicyErrorCode = Literal[
    "PIPELINE_EXECUTION_DISABLED",
    "PIPELINE_REGISTRY_DISABLED",
    "PIPELINE_POLICY_INVALID",
    "PIPELINE_NOT_REGISTERED",
]
PIPELINE_POLICY_ERROR_CODES: Final = frozenset(
    {
        "PIPELINE_EXECUTION_DISABLED",
        "PIPELINE_REGISTRY_DISABLED",
        "PIPELINE_POLICY_INVALID",
        "PIPELINE_NOT_REGISTERED",
    }
)


class PipelineMCPPolicyError(PermissionError):
    """An MCP CI/CD pipeline call lacks valid operator authorization or registration."""

    def __init__(
        self, code: PipelinePolicyErrorCode, message: str | None = None
    ) -> None:
        self.code: PipelinePolicyErrorCode = code
        default_messages: dict[PipelinePolicyErrorCode, str] = {
            "PIPELINE_EXECUTION_DISABLED": (
                "MCP pipeline execution is disabled by default; configure exact "
                f"operator-registered pipeline IDs in {PIPELINE_EXECUTION_ALLOWLIST_ENV}"
            ),
            "PIPELINE_REGISTRY_DISABLED": (
                "No operator pipeline registry is configured; set "
                f"{PIPELINE_REGISTRY_ENV} to an operator-owned JSON registry file"
            ),
            "PIPELINE_POLICY_INVALID": (
                "Invalid MCP pipeline operator configuration; check "
                f"{PIPELINE_REGISTRY_ENV}, {PIPELINE_EXECUTION_ALLOWLIST_ENV}, and "
                f"{PIPELINE_WORKSPACE_ENV}"
            ),
            "PIPELINE_NOT_REGISTERED": (
                "Requested pipeline ID is not registered in the operator pipeline registry"
            ),
        }
        super().__init__(message or default_messages[code])


def _is_valid_pipeline_id(value: Any) -> bool:
    """Return True iff value is a safe canonical pipeline identifier."""
    return (
        isinstance(value, str)
        and bool(_PIPELINE_ID_RE.fullmatch(value))
        and ".." not in value
    )


def _read_regular_file_text(path: Path, *, max_bytes: int) -> str:
    """Read UTF-8 text from an existing, absolute, non-symlink regular file."""
    if not path.is_absolute() or path.is_symlink():
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError as exc:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
            raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            raw = fh.read(max_bytes + 1)
    except PipelineMCPPolicyError:
        raise
    except OSError as exc:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID") from exc
    finally:
        if fd >= 0:
            os.close(fd)
    if len(raw) > max_bytes:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID") from exc


def _parse_json_no_duplicate_keys(text: str) -> Any:
    """Parse JSON while rejecting duplicate keys inside any object."""

    def _check_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, val in pairs:
            if key in result:
                raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
            result[key] = val
        return result

    try:
        return json.loads(text, object_pairs_hook=_check_pairs)
    except PipelineMCPPolicyError:
        raise
    except json.JSONDecodeError as exc:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID") from exc


def _parse_allowed_pipelines(*, required: bool) -> frozenset[str]:
    """Parse explicit operator actuation grants from PIPELINE_EXECUTION_ALLOWLIST_ENV."""
    configured = os.environ.get(PIPELINE_EXECUTION_ALLOWLIST_ENV, "")
    if len(configured) > MAX_ENV_VALUE_LEN:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    if not configured.strip():
        if required:
            raise PipelineMCPPolicyError("PIPELINE_EXECUTION_DISABLED")
        return frozenset()
    entries = [entry.strip() for entry in configured.split(",")]
    grants = frozenset(entries)
    if len(entries) != len(grants) or not all(
        _is_valid_pipeline_id(entry) for entry in entries
    ):
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    return grants


def _load_operator_registry(*, required: bool) -> tuple[bool, dict[str, Path]]:
    """Load the operator-owned pipeline ID -> config path mapping."""
    configured = os.environ.get(PIPELINE_REGISTRY_ENV, "")
    if len(configured) > MAX_ENV_VALUE_LEN:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    stripped = configured.strip()
    if not stripped:
        if required:
            raise PipelineMCPPolicyError("PIPELINE_REGISTRY_DISABLED")
        return False, {}
    if "\x00" in stripped:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")

    workspace = _resolve_operator_workspace()
    resolved_workspace = workspace.resolve() if workspace is not None else None

    registry_path = Path(stripped)
    if resolved_workspace is not None and registry_path.resolve().is_relative_to(
        resolved_workspace
    ):
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    text = _read_regular_file_text(registry_path, max_bytes=MAX_REGISTRY_BYTES)
    parsed = _parse_json_no_duplicate_keys(text)
    if not isinstance(parsed, dict):
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")

    registry: dict[str, Path] = {}
    for pipeline_id, raw_target in parsed.items():
        if (
            not _is_valid_pipeline_id(pipeline_id)
            or not isinstance(raw_target, str)
            or not raw_target
            or raw_target != raw_target.strip()
            or "\x00" in raw_target
        ):
            raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
        target = Path(raw_target)
        if (
            not target.is_absolute()
            or target.is_symlink()
            or target.suffix.lower() not in _ALLOWED_CONFIG_SUFFIXES
            or not target.is_file()
        ):
            raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
        if resolved_workspace is not None and target.resolve().is_relative_to(
            resolved_workspace
        ):
            raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
        registry[pipeline_id] = target
    return True, registry


def _resolve_operator_workspace() -> Path | None:
    """Resolve optional operator-configured metrics/execution workspace directory."""
    configured = os.environ.get(PIPELINE_WORKSPACE_ENV, "")
    if len(configured) > MAX_ENV_VALUE_LEN:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    stripped = configured.strip()
    if not stripped:
        return None
    if "\x00" in stripped:
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    workspace = Path(stripped)
    if not workspace.is_absolute() or workspace.is_symlink() or not workspace.is_dir():
        raise PipelineMCPPolicyError("PIPELINE_POLICY_INVALID")
    return workspace


def _load_config_data(path: Path) -> Any:
    """Load a validated operator-registered YAML or JSON pipeline config."""
    text = _read_regular_file_text(path, max_bytes=MAX_CONFIG_BYTES)
    try:
        if path.suffix.lower() in {".yaml", ".yml"}:
            return yaml.safe_load(text)
        return json.loads(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise PipelineMCPPolicyError(
            "PIPELINE_POLICY_INVALID",
            "Registered pipeline configuration could not be parsed",
        ) from exc


@mcp_tool(category="ci_cd_automation")
def pipeline_list() -> dict[str, Any]:
    """List operator-registered CI/CD pipelines available to MCP callers.

    Reads pipeline registrations from ``CODOMYRMEX_MCP_PIPELINE_REGISTRY`` and
    marks which IDs are explicitly authorized for execution via
    ``CODOMYRMEX_MCP_ALLOWED_PIPELINES``. Does not accept caller-supplied
    filesystem paths or return ``config_path`` fields.

    Returns:
        Dictionary with status, registry_configured, count, and pipelines.
    """
    try:
        configured, registry = _load_operator_registry(required=False)
        allowed = _parse_allowed_pipelines(required=False)
        if not configured:
            return {
                "status": "success",
                "registry_configured": False,
                "count": 0,
                "pipelines": [],
            }

        from codomyrmex.ci_cd_automation import PipelineManager

        manager = PipelineManager()
        pipelines_out: list[dict[str, Any]] = []
        for pipeline_id in sorted(registry):
            try:
                data = _load_config_data(registry[pipeline_id])
            except (PipelineMCPPolicyError, json.JSONDecodeError, yaml.YAMLError):
                continue
            if (
                not isinstance(data, dict)
                or data.get("name") != pipeline_id
                or not isinstance(data.get("stages"), list)
            ):
                continue
            try:
                pipeline = manager.create_pipeline(data)
            except Exception:
                continue
            pipelines_out.append(
                {
                    "name": pipeline.name,
                    "description": pipeline.description,
                    "status": pipeline.status.value,
                    "stages": len(pipeline.stages),
                    "jobs": sum(len(stage.jobs) for stage in pipeline.stages),
                    "execution_authorized": pipeline.name in allowed,
                }
            )

        return {
            "status": "success",
            "registry_configured": True,
            "count": len(pipelines_out),
            "pipelines": pipelines_out,
        }
    except PipelineMCPPolicyError as exc:
        return {
            "status": "error",
            "error_code": exc.code,
            "message": str(exc),
        }
    except Exception:
        logger.exception("Unexpected error in MCP pipeline_list")
        return {
            "status": "error",
            "message": "Internal error while listing registered pipelines",
        }


@mcp_tool(
    category="ci_cd_automation",
    description=(
        "Validate or execute an operator-registered CI/CD pipeline by ID. "
        "Caller-selected config paths are never accepted over MCP; non-dry-run "
        "execution is disabled by default unless explicitly authorized by the "
        "host operator via CODOMYRMEX_MCP_PIPELINE_REGISTRY and "
        "CODOMYRMEX_MCP_ALLOWED_PIPELINES."
    ),
    destructive=True,
)
def pipeline_run(
    pipeline_name: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate or execute an operator-registered CI/CD pipeline by ID.

    Arbitrary ``config_path`` execution is intentionally excluded from MCP and
    remains available only through the trusted local Python/CLI API.

    Args:
        pipeline_name: Canonical ID of a pipeline registered by the host
            operator in ``CODOMYRMEX_MCP_PIPELINE_REGISTRY``.
        dry_run: If True, validate the registered pipeline configuration
            without executing stage commands.

    Returns:
        Dictionary with validation or execution status, duration, and stage/job results.
    """
    try:
        if not isinstance(dry_run, bool):
            raise PipelineMCPPolicyError(
                "PIPELINE_POLICY_INVALID", "dry_run must be a boolean"
            )

        if not dry_run:
            allowed = _parse_allowed_pipelines(required=True)
            if not _is_valid_pipeline_id(pipeline_name) or pipeline_name not in allowed:
                raise PipelineMCPPolicyError("PIPELINE_EXECUTION_DISABLED")

        _, registry = _load_operator_registry(required=True)
        if not _is_valid_pipeline_id(pipeline_name) or pipeline_name not in registry:
            raise PipelineMCPPolicyError("PIPELINE_NOT_REGISTERED")

        config_data = _load_config_data(registry[pipeline_name])
        if not isinstance(config_data, dict):
            return {
                "status": "error",
                "dry_run": dry_run,
                "pipeline": pipeline_name,
                "valid": False,
                "errors": ["Pipeline configuration must be a mapping"],
                "message": "Pipeline configuration must be a mapping",
            }

        from codomyrmex.ci_cd_automation import (
            PipelineManager,
            validate_pipeline_config,
        )
        from codomyrmex.ci_cd_automation.pipeline.models import PipelineStatus

        is_valid, errors = validate_pipeline_config(config_data)
        configured_name = config_data.get("name")
        if configured_name != pipeline_name:
            errors.append(
                f"Config pipeline name '{configured_name}' does not match "
                f"registered pipeline '{pipeline_name}'"
            )
            is_valid = False

        if not is_valid:
            return {
                "status": "error",
                "dry_run": dry_run,
                "pipeline": pipeline_name,
                "valid": False,
                "errors": errors,
                "message": (
                    f"Pipeline configuration validation failed: {'; '.join(errors)}"
                ),
            }

        if dry_run:
            stages = config_data.get("stages", [])
            return {
                "status": "success",
                "dry_run": True,
                "pipeline": pipeline_name,
                "valid": True,
                "stages": len(stages),
                "jobs": sum(len(stage.get("jobs", [])) for stage in stages),
                "stage_names": [stage["name"] for stage in stages],
                "message": f"Pipeline '{pipeline_name}' validated successfully",
            }

        workspace = _resolve_operator_workspace()
        manager = PipelineManager(
            workspace_dir=str(workspace) if workspace is not None else None
        )
        manager.create_pipeline(config_data)
        result = manager.run_pipeline(pipeline_name)

        stage_results = [
            {
                "name": stage.name,
                "status": stage.status.value,
                "jobs": [
                    {
                        "name": job.name,
                        "status": job.status.value,
                        "output": job.output,
                        "error": job.error,
                    }
                    for job in stage.jobs
                ],
            }
            for stage in result.stages
        ]

        succeeded = result.status == PipelineStatus.SUCCESS
        response: dict[str, Any] = {
            "status": "success" if succeeded else "error",
            "dry_run": False,
            "pipeline": result.name,
            "pipeline_status": result.status.value,
            "duration": result.duration,
            "stages": stage_results,
        }
        if not succeeded:
            failed_jobs = [
                f"{stage.name}/{job.name}: {job.error.strip()}"
                if job.error.strip()
                else f"{stage.name}/{job.name}"
                for stage in result.stages
                for job in stage.jobs
                if job.status == PipelineStatus.FAILURE
            ]
            response["message"] = (
                f"Pipeline '{result.name}' failed: {'; '.join(failed_jobs)}"
                if failed_jobs
                else (
                    f"Pipeline '{result.name}' finished with status "
                    f"'{result.status.value}'"
                )
            )
        return response
    except PipelineMCPPolicyError as exc:
        return {
            "status": "error",
            "dry_run": dry_run,
            "pipeline": pipeline_name,
            "error_code": exc.code,
            "message": str(exc),
        }
    except Exception:
        logger.exception("Unexpected error in MCP pipeline_run for %r", pipeline_name)
        return {
            "status": "error",
            "dry_run": dry_run,
            "pipeline": pipeline_name,
            "message": "Internal error while processing pipeline request",
        }


@mcp_tool(category="ci_cd_automation")
def build_status(
    pipeline_name: str = "build",
) -> dict[str, Any]:
    """Get persisted health and status metrics for a named CI/CD pipeline.

    Reads metrics from the operator-configured ``CODOMYRMEX_MCP_PIPELINE_WORKSPACE``
    directory (or the server working directory when unset). Does not accept
    caller-supplied filesystem paths.

    Args:
        pipeline_name: Canonical ID of the pipeline to check (default: ``'build'``).

    Returns:
        Dictionary with status, pipeline name, and persisted health metrics.
    """
    try:
        if not _is_valid_pipeline_id(pipeline_name):
            raise PipelineMCPPolicyError(
                "PIPELINE_POLICY_INVALID",
                "Invalid pipeline identifier",
            )

        from codomyrmex.ci_cd_automation import monitor_pipeline_health

        workspace = _resolve_operator_workspace()
        health = monitor_pipeline_health(
            pipeline_name,
            workspace_dir=str(workspace) if workspace is not None else None,
        )
        return {
            "status": "success",
            "pipeline": pipeline_name,
            "health": health,
        }
    except PipelineMCPPolicyError as exc:
        return {
            "status": "error",
            "pipeline": pipeline_name,
            "error_code": exc.code,
            "message": str(exc),
        }
    except Exception:
        logger.exception("Unexpected error in MCP build_status for %r", pipeline_name)
        return {
            "status": "error",
            "pipeline": pipeline_name,
            "message": "Internal error while retrieving pipeline status",
        }
