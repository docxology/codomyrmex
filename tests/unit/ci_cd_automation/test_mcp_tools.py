"""Zero-mock unit tests for ci_cd_automation MCP tools."""

import json
from pathlib import Path

import pytest
import yaml

from codomyrmex.ci_cd_automation.mcp_tools import (
    build_status,
    pipeline_list,
    pipeline_run,
)
from codomyrmex.ci_cd_automation.pipeline.pipeline_monitor import PipelineMonitor


def _write_yaml(path: Path, data: dict) -> Path:
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


@pytest.mark.unit
class TestPipelineListTool:
    """Tests for pipeline_list MCP tool."""

    def test_empty_workspace_returns_empty_list(self, tmp_path):
        result = pipeline_list(workspace_dir=str(tmp_path))
        assert result["status"] == "success"
        assert result["pipelines"] == []
        assert result["count"] == 0
        assert result["workspace_dir"] == str(tmp_path)

    def test_missing_workspace_returns_error(self, tmp_path):
        missing = tmp_path / "does_not_exist"
        result = pipeline_list(workspace_dir=str(missing))
        assert result["status"] == "error"
        assert "not found" in result["message"].lower()

    def test_discovers_yaml_and_json_pipeline_configs_and_ignores_other_files(
        self, tmp_path
    ):
        yaml_cfg = _write_yaml(
            tmp_path / "ci.yaml",
            {
                "name": "ci-yaml",
                "description": "Main CI pipeline",
                "stages": [
                    {
                        "name": "build",
                        "jobs": [{"name": "compile", "commands": ["echo build"]}],
                    },
                    {
                        "name": "test",
                        "jobs": [
                            {"name": "unit", "commands": ["echo unit"]},
                            {"name": "lint", "commands": ["echo lint"]},
                        ],
                    },
                ],
            },
        )
        pipelines_dir = tmp_path / ".pipelines"
        pipelines_dir.mkdir()
        json_cfg = _write_json(
            pipelines_dir / "deploy.json",
            {
                "name": "deploy-json",
                "description": "Release pipeline",
                "stages": [
                    {
                        "name": "publish",
                        "jobs": [{"name": "upload", "commands": ["echo publish"]}],
                    }
                ],
            },
        )
        # Non-pipeline JSON and invalid YAML should be ignored without error
        _write_json(tmp_path / "unrelated.json", {"version": "1.0", "items": [1, 2]})
        (tmp_path / "broken.yml").write_text(":\n  - [invalid", encoding="utf-8")

        result = pipeline_list(workspace_dir=str(tmp_path))
        assert result["status"] == "success"
        assert result["count"] == 2

        by_name = {entry["name"]: entry for entry in result["pipelines"]}
        assert set(by_name.keys()) == {"ci-yaml", "deploy-json"}
        assert by_name["ci-yaml"]["stages"] == 2
        assert by_name["ci-yaml"]["jobs"] == 3
        assert by_name["ci-yaml"]["config_path"] == str(yaml_cfg)
        assert by_name["deploy-json"]["stages"] == 1
        assert by_name["deploy-json"]["jobs"] == 1
        assert by_name["deploy-json"]["config_path"] == str(json_cfg)


@pytest.mark.unit
class TestPipelineRunTool:
    """Tests for pipeline_run MCP tool."""

    def test_missing_config_path_returns_error(self):
        result = pipeline_run("build")
        assert result["status"] == "error"
        assert result["pipeline"] == "build"
        assert "config_path" in result["message"]

    def test_nonexistent_config_path_returns_error(self, tmp_path):
        missing = tmp_path / "missing.yaml"
        result = pipeline_run("build", config_path=str(missing))
        assert result["status"] == "error"
        assert "not found" in result["message"].lower()

    def test_dry_run_rejects_invalid_config(self, tmp_path):
        cfg = _write_yaml(
            tmp_path / "invalid.yaml",
            {
                "name": "bad-pipe",
                "stages": [
                    {
                        "name": "build",
                        "jobs": [{"name": "empty_job", "commands": []}],
                    }
                ],
            },
        )
        result = pipeline_run("bad-pipe", dry_run=True, config_path=str(cfg))
        assert result["status"] == "error"
        assert result["dry_run"] is True
        assert result["valid"] is False
        assert any("cannot be empty" in err for err in result["errors"])

    def test_dry_run_rejects_pipeline_name_mismatch(self, tmp_path):
        cfg = _write_yaml(
            tmp_path / "named.yaml",
            {
                "name": "actual-name",
                "stages": [
                    {
                        "name": "build",
                        "jobs": [{"name": "step", "commands": ["echo ok"]}],
                    }
                ],
            },
        )
        result = pipeline_run("different-name", dry_run=True, config_path=str(cfg))
        assert result["status"] == "error"
        assert result["valid"] is False
        assert any("does not match" in err for err in result["errors"])

    def test_dry_run_validates_without_executing_commands(self, tmp_path):
        marker = tmp_path / "should_not_exist.txt"
        cfg = _write_yaml(
            tmp_path / "dry.yaml",
            {
                "name": "dry-pipe",
                "stages": [
                    {
                        "name": "prepare",
                        "jobs": [
                            {"name": "step1", "commands": [f"echo ran > {marker}"]},
                            {"name": "step2", "commands": ["echo step2"]},
                        ],
                    },
                    {
                        "name": "verify",
                        "jobs": [{"name": "check", "commands": ["echo ok"]}],
                    },
                ],
            },
        )
        result = pipeline_run("dry-pipe", dry_run=True, config_path=str(cfg))
        assert result["status"] == "success"
        assert result["dry_run"] is True
        assert result["valid"] is True
        assert result["stages"] == 2
        assert result["jobs"] == 3
        assert result["stage_names"] == ["prepare", "verify"]
        assert not marker.exists()

    def test_real_execution_succeeds_and_returns_stage_output(self, tmp_path):
        cfg = _write_yaml(
            tmp_path / "echo.yaml",
            {
                "name": "echo-pipe",
                "stages": [
                    {
                        "name": "greet",
                        "jobs": [
                            {
                                "name": "say_hello",
                                "commands": ["echo hello_from_pipeline"],
                            }
                        ],
                    }
                ],
            },
        )
        result = pipeline_run("echo-pipe", dry_run=False, config_path=str(cfg))
        assert result["status"] == "success"
        assert result["dry_run"] is False
        assert result["pipeline"] == "echo-pipe"
        assert result["pipeline_status"] == "success"
        assert result["duration"] >= 0.0
        assert len(result["stages"]) == 1
        assert result["stages"][0]["name"] == "greet"
        assert result["stages"][0]["status"] == "success"
        job = result["stages"][0]["jobs"][0]
        assert job["name"] == "say_hello"
        assert job["status"] == "success"
        assert "hello_from_pipeline" in job["output"]

    def test_real_execution_returns_error_when_command_fails(self, tmp_path):
        cfg = _write_json(
            tmp_path / "fail.json",
            {
                "name": "failing-pipe",
                "stages": [
                    {
                        "name": "check",
                        "jobs": [{"name": "boom", "commands": ["exit 1"]}],
                    }
                ],
            },
        )
        result = pipeline_run("failing-pipe", dry_run=False, config_path=str(cfg))
        assert result["status"] == "error"
        assert result["dry_run"] is False
        assert result["pipeline"] == "failing-pipe"
        assert result["pipeline_status"] == "failure"
        assert result["stages"][0]["status"] == "failure"
        assert result["stages"][0]["jobs"][0]["status"] == "failure"
        assert "failing-pipe" in result["message"]


@pytest.mark.unit
class TestBuildStatusTool:
    """Tests for build_status MCP tool."""

    def test_unknown_pipeline_reports_unknown_health(self, tmp_path):
        result = build_status("unseen-build", workspace_dir=str(tmp_path))
        assert result["status"] == "success"
        assert result["pipeline"] == "unseen-build"
        health = result["health"]
        assert health["pipeline_name"] == "unseen-build"
        assert health["status"] == "unknown"
        assert health["last_execution"] is None
        assert health["success_rate"] == 0.0
        assert health["active_executions"] == 0
        assert health["recent_failures"] == []

    def test_reads_persisted_healthy_and_unhealthy_executions(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))

        ok_id = monitor.start_monitoring("build")
        monitor.record_stage_completion(ok_id, "compile", success=True)
        monitor.record_job_completion(ok_id, "wheel", success=True)
        monitor.finish_monitoring(ok_id, status="completed")

        ok_result = build_status("build", workspace_dir=str(tmp_path))
        assert ok_result["status"] == "success"
        assert ok_result["pipeline"] == "build"
        assert ok_result["health"]["status"] == "healthy"
        assert ok_result["health"]["success_rate"] == 100.0
        assert ok_result["health"]["last_execution"] is not None

        bad_id = monitor.start_monitoring("nightly")
        monitor.record_job_completion(
            bad_id, "e2e", success=False, error_message="timeout"
        )
        monitor.finish_monitoring(bad_id, status="failed")

        bad_result = build_status("nightly", workspace_dir=str(tmp_path))
        assert bad_result["status"] == "success"
        assert bad_result["health"]["status"] == "unhealthy"
        assert bad_result["health"]["success_rate"] == 0.0
        assert len(bad_result["health"]["recent_failures"]) == 1
        assert bad_result["health"]["recent_failures"][0]["execution_id"] == bad_id
