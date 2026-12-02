"""MCP tools for the ci_cd_automation module."""

import json
from pathlib import Path
from typing import Any

import yaml

from codomyrmex.model_context_protocol.decorators import mcp_tool


def _load_config_file(path: Path) -> Any:
    """Load a YAML or JSON pipeline configuration file."""
    with open(path, encoding="utf-8") as fh:
        if path.suffix.lower() in {".yaml", ".yml"}:
            return yaml.safe_load(fh)
        return json.load(fh)


@mcp_tool(category="ci_cd_automation")
def pipeline_list(workspace_dir: str | None = None) -> dict[str, Any]:
    """List all configured CI/CD pipelines discovered in the workspace.

    Args:
        workspace_dir: Optional directory containing YAML/JSON pipeline configs
            (default: current working directory and its ``.pipelines`` directory
            when present).

    Returns:
        Dictionary with status, workspace_dir, count, and configured pipelines.
    """
    try:
        from codomyrmex.ci_cd_automation import PipelineManager

        base = Path(workspace_dir) if workspace_dir is not None else Path.cwd()
        if not base.is_dir():
            return {
                "status": "error",
                "workspace_dir": str(base),
                "message": f"Workspace directory not found: {base}",
            }

        search_dirs = [base]
        pipelines_subdir = base / ".pipelines"
        if pipelines_subdir.is_dir() and pipelines_subdir.resolve() != base.resolve():
            search_dirs.append(pipelines_subdir)

        candidate_files: list[tuple[Path, dict[str, Any]]] = []
        seen_paths: set[Path] = set()
        for directory in search_dirs:
            for entry in sorted(directory.iterdir()):
                if not entry.is_file():
                    continue
                if entry.suffix.lower() not in {".yaml", ".yml", ".json"}:
                    continue
                resolved = entry.resolve()
                if resolved in seen_paths:
                    continue
                seen_paths.add(resolved)
                try:
                    data = _load_config_file(entry)
                except (OSError, json.JSONDecodeError, yaml.YAMLError):
                    continue
                if (
                    isinstance(data, dict)
                    and isinstance(data.get("name"), str)
                    and bool(data["name"].strip())
                    and isinstance(data.get("stages"), list)
                    and all(isinstance(stage, dict) for stage in data["stages"])
                ):
                    candidate_files.append((entry, data))

        if not candidate_files:
            return {
                "status": "success",
                "workspace_dir": str(base),
                "count": 0,
                "pipelines": [],
            }

        manager = PipelineManager(workspace_dir=workspace_dir)
        config_paths: dict[str, str] = {}
        for config_file, data in candidate_files:
            try:
                pipeline = manager.create_pipeline(data)
                config_paths[pipeline.name] = str(config_file)
            except Exception:
                continue

        pipelines_out = [
            {
                "name": p.name,
                "description": p.description,
                "status": p.status.value,
                "stages": len(p.stages),
                "jobs": sum(len(stage.jobs) for stage in p.stages),
                "config_path": config_paths.get(p.name, ""),
            }
            for p in manager.list_pipelines()
        ]
        return {
            "status": "success",
            "workspace_dir": str(base),
            "count": len(pipelines_out),
            "pipelines": pipelines_out,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


@mcp_tool(category="ci_cd_automation")
def pipeline_run(
    pipeline_name: str,
    dry_run: bool = False,
    config_path: str | None = None,
) -> dict[str, Any]:
    """Validate or execute a named CI/CD pipeline from a configuration file.

    Args:
        pipeline_name: Name of the pipeline defined in ``config_path``
        dry_run: If True, validate the configuration without executing stages
        config_path: Path to a YAML or JSON pipeline configuration file

    Returns:
        Dictionary with validation or execution status, duration, and stage/job results.
    """
    try:
        if not config_path or not str(config_path).strip():
            return {
                "status": "error",
                "pipeline": pipeline_name,
                "message": "config_path is required to load and execute a pipeline",
            }

        path = Path(config_path)
        if not path.is_file():
            return {
                "status": "error",
                "pipeline": pipeline_name,
                "config_path": str(config_path),
                "message": f"Pipeline config file not found: {config_path}",
            }

        config_data = _load_config_file(path)
        if not isinstance(config_data, dict):
            return {
                "status": "error",
                "dry_run": dry_run,
                "pipeline": pipeline_name,
                "config_path": str(path),
                "valid": False,
                "errors": ["Pipeline configuration must be a mapping"],
                "message": "Pipeline configuration must be a mapping",
            }

        from codomyrmex.ci_cd_automation import run_pipeline, validate_pipeline_config
        from codomyrmex.ci_cd_automation.pipeline.models import PipelineStatus

        is_valid, errors = validate_pipeline_config(config_data)
        configured_name = config_data.get("name")
        if (
            isinstance(configured_name, str)
            and configured_name.strip()
            and configured_name != pipeline_name
        ):
            errors.append(
                f"Config pipeline name '{configured_name}' does not match "
                f"requested pipeline '{pipeline_name}'"
            )
            is_valid = False

        if not is_valid:
            return {
                "status": "error",
                "dry_run": dry_run,
                "pipeline": pipeline_name,
                "config_path": str(path),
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
                "config_path": str(path),
                "valid": True,
                "stages": len(stages),
                "jobs": sum(len(stage.get("jobs", [])) for stage in stages),
                "stage_names": [stage["name"] for stage in stages],
                "message": f"Pipeline '{pipeline_name}' validated successfully",
            }

        result = run_pipeline(pipeline_name, config_path=str(path))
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
            "config_path": str(path),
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
    except Exception as e:
        return {"status": "error", "pipeline": pipeline_name, "message": str(e)}


@mcp_tool(category="ci_cd_automation")
def build_status(
    pipeline_name: str = "build",
    workspace_dir: str | None = None,
) -> dict[str, Any]:
    """Get the current health and status of a CI/CD pipeline.

    Args:
        pipeline_name: Name of the pipeline to check (default: 'build')
        workspace_dir: Optional workspace directory containing persisted metrics

    Returns:
        Dictionary with status, pipeline name, and persisted health metrics.
    """
    try:
        from codomyrmex.ci_cd_automation import monitor_pipeline_health

        health = monitor_pipeline_health(pipeline_name, workspace_dir=workspace_dir)
        return {
            "status": "success",
            "pipeline": pipeline_name,
            "health": health,
        }
    except Exception as e:
        return {"status": "error", "pipeline": pipeline_name, "message": str(e)}
