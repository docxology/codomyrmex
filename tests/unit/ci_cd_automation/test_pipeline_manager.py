"""Comprehensive unit tests for ci_cd_automation.pipeline.manager.PipelineManager.

Tests cover: constructor init, pipeline creation from JSON/YAML, config parsing,
pipeline validation, stage dependency validation, variable substitution,
conditional execution, visualization, optimization, save/load round-trip,
parallel execution, synchronous pipeline runs, and cancellation.

Zero-mock policy: all tests use real objects and tmp_path for filesystem.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
import yaml

from codomyrmex.ci_cd_automation.pipeline.manager import PipelineManager
from codomyrmex.ci_cd_automation.pipeline.models import (
    Pipeline,
    PipelineJob,
    PipelineStage,
    PipelineStatus,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _minimal_config() -> dict:
    """Return the smallest valid pipeline config."""
    return {
        "name": "test_pipeline",
        "stages": [
            {
                "name": "build",
                "jobs": [
                    {
                        "name": "compile",
                        "commands": ["echo hello"],
                    }
                ],
            }
        ],
    }


def _multi_stage_config() -> dict:
    """Return a config with multiple stages and dependencies."""
    return {
        "name": "multi_stage",
        "description": "Pipeline with multiple stages",
        "variables": {"VERSION": "1.0.0"},
        "triggers": {},
        "timeout": 3600,
        "stages": [
            {
                "name": "build",
                "dependencies": [],
                "environment": {"BUILD_TYPE": "release"},
                "allow_failure": False,
                "parallel": True,
                "jobs": [
                    {
                        "name": "compile",
                        "commands": ["echo build ${VERSION}"],
                        "environment": {},
                        "artifacts": ["build/output.bin"],
                        "dependencies": [],
                        "timeout": 600,
                        "retry_count": 1,
                        "allow_failure": False,
                    },
                    {
                        "name": "lint",
                        "commands": ["echo lint"],
                        "timeout": 300,
                    },
                ],
            },
            {
                "name": "test",
                "dependencies": ["build"],
                "parallel": False,
                "jobs": [
                    {
                        "name": "unit_tests",
                        "commands": ["echo test"],
                    }
                ],
            },
            {
                "name": "deploy",
                "dependencies": ["test"],
                "allow_failure": True,
                "jobs": [
                    {
                        "name": "deploy_staging",
                        "commands": ["echo deploy"],
                        "allow_failure": True,
                    }
                ],
            },
        ],
    }


def _write_config(tmp_path, config, filename="pipeline.json"):
    """Write a pipeline config dict to a file and return the path."""
    path = tmp_path / filename
    with open(path, "w") as f:
        if filename.endswith((".yaml", ".yml")):
            yaml.dump(config, f, default_flow_style=False)
        else:
            json.dump(config, f, indent=2)
    return str(path)


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestPipelineManagerInit:
    """Tests for PipelineManager constructor."""

    def test_init_default_workspace(self, tmp_path):
        """Constructor creates workspace dirs when workspace_dir is given."""
        workspace = str(tmp_path / "ws")
        mgr = PipelineManager(workspace_dir=workspace)
        assert mgr.workspace_dir == workspace
        assert os.path.isdir(workspace)
        assert os.path.isdir(os.path.join(workspace, "artifacts"))
        assert mgr.pipelines == {}
        assert mgr.active_executions == {}

    def test_init_without_workspace_uses_cwd(self, tmp_path):
        """When no workspace_dir is passed, uses cwd/.pipelines."""
        original_cwd = os.getcwd()
        os.chdir(tmp_path)
        try:
            mgr = PipelineManager()
            expected = os.path.join(str(tmp_path), ".pipelines")
            assert mgr.workspace_dir == expected
            assert os.path.isdir(expected)
        finally:
            os.chdir(original_cwd)

    def test_init_idempotent_dirs(self, tmp_path):
        """Creating PipelineManager twice with same dir does not raise."""
        workspace = str(tmp_path / "ws")
        PipelineManager(workspace_dir=workspace)
        PipelineManager(workspace_dir=workspace)
        assert os.path.isdir(workspace)


@pytest.mark.unit
class TestCreatePipeline:
    """Tests for create_pipeline (file-based creation)."""

    def test_create_from_json(self, tmp_path):
        config = _minimal_config()
        path = _write_config(tmp_path, config, "pipeline.json")
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr.create_pipeline(path)
        assert pipeline.name == "test_pipeline"
        assert len(pipeline.stages) == 1
        assert pipeline.stages[0].name == "build"
        assert len(pipeline.stages[0].jobs) == 1
        assert pipeline.stages[0].jobs[0].name == "compile"

    def test_create_from_yaml(self, tmp_path):
        config = _minimal_config()
        path = _write_config(tmp_path, config, "pipeline.yaml")
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr.create_pipeline(path)
        assert pipeline.name == "test_pipeline"

    def test_create_from_yml(self, tmp_path):
        config = _minimal_config()
        path = _write_config(tmp_path, config, "pipeline.yml")
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr.create_pipeline(path)
        assert pipeline.name == "test_pipeline"

    def test_create_pipeline_registers(self, tmp_path):
        config = _minimal_config()
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        assert "test_pipeline" in mgr.pipelines

    def test_create_pipeline_multi_stage(self, tmp_path):
        config = _multi_stage_config()
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr.create_pipeline(path)
        assert len(pipeline.stages) == 3
        assert pipeline.stages[1].dependencies == ["build"]
        assert pipeline.stages[0].jobs[0].retry_count == 1

    def test_create_from_mapping(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr.create_pipeline(_minimal_config())
        assert pipeline.name == "test_pipeline"
        assert pipeline.stages[0].jobs[0].commands == ["echo hello"]
        assert "test_pipeline" in mgr.pipelines

    def test_create_from_pathlike(self, tmp_path):
        path = Path(_write_config(tmp_path, _minimal_config(), "pipeline.yaml"))
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr.create_pipeline(path).name == "test_pipeline"

    def test_module_level_functions(self):
        from codomyrmex.ci_cd_automation import (
            create_pipeline,
            validate_pipeline_config,
        )

        assert validate_pipeline_config(_minimal_config()) == (True, [])
        assert create_pipeline(_minimal_config()).name == "test_pipeline"

    def test_create_pipeline_bad_path_raises(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        with pytest.raises((FileNotFoundError, OSError)):
            mgr.create_pipeline("/nonexistent/path.json")

    def test_create_pipeline_invalid_json_raises(self, tmp_path):
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("{invalid json!!!")
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        with pytest.raises((json.JSONDecodeError, ValueError)):
            mgr.create_pipeline(str(bad_file))

    def test_create_pipeline_defaults(self, tmp_path):
        """Config missing optional fields gets correct defaults."""
        config = {"stages": []}
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr.create_pipeline(path)
        assert pipeline.name == "unnamed_pipeline"
        assert pipeline.description == ""
        assert pipeline.variables == {}
        assert pipeline.timeout == 7200

    @pytest.mark.parametrize("fields", [{}, {"stages": None}, {"stages": {}}])
    def test_missing_or_malformed_stages_rejected(self, tmp_path, fields):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "invalid", **fields}
        valid, errors = mgr.validate_pipeline_config(config)
        assert not valid and any("stages" in error.lower() for error in errors)
        with pytest.raises(ValueError, match="(?i)stages"):
            mgr.create_pipeline(config)
        assert mgr.get_pipeline_status("invalid") is None

    def test_explicit_empty_stages_preserve_noop_execution(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "noop", "stages": []}
        assert mgr.validate_pipeline_config(config) == (
            False,
            ["Pipeline must define at least one stage"],
        )
        pipeline = mgr.create_pipeline(config)
        assert pipeline.stages == []
        assert mgr.run_pipeline("noop").status is PipelineStatus.SUCCESS


@pytest.mark.unit
class TestParsePipelineConfig:
    """Tests for _parse_pipeline_config (internal parsing logic)."""

    def test_parse_full_config(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = _multi_stage_config()
        pipeline = mgr._parse_pipeline_config(config)
        assert pipeline.name == "multi_stage"
        assert pipeline.description == "Pipeline with multiple stages"
        assert pipeline.variables == {"VERSION": "1.0.0"}
        assert pipeline.timeout == 3600

    def test_parse_job_fields(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = _multi_stage_config()
        pipeline = mgr._parse_pipeline_config(config)
        compile_job = pipeline.stages[0].jobs[0]
        assert compile_job.commands == ["echo build ${VERSION}"]
        assert compile_job.artifacts == ["build/output.bin"]
        assert compile_job.timeout == 600
        assert compile_job.retry_count == 1
        assert compile_job.allow_failure is False

    def test_parse_stage_properties(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = _multi_stage_config()
        pipeline = mgr._parse_pipeline_config(config)
        build_stage = pipeline.stages[0]
        assert build_stage.parallel is True
        assert build_stage.allow_failure is False
        assert build_stage.environment == {"BUILD_TYPE": "release"}
        test_stage = pipeline.stages[1]
        assert test_stage.parallel is False
        assert test_stage.dependencies == ["build"]

    def test_parse_empty_stages(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr._parse_pipeline_config({"name": "empty", "stages": []})
        assert pipeline.stages == []


@pytest.mark.unit
class TestValidatePipelineConfig:
    """Tests for validate_pipeline_config."""

    def test_valid_config(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = _minimal_config()
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is True
        assert errors == []

    def test_missing_name(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {
            "stages": [{"name": "s1", "jobs": [{"name": "j1", "commands": ["echo"]}]}]
        }
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert any("name" in e.lower() for e in errors)

    def test_missing_stages(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1"}
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert any("stages" in e.lower() for e in errors)

    def test_missing_both(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        is_valid, errors = mgr.validate_pipeline_config({})
        assert is_valid is False
        assert len(errors) >= 2

    def test_name_not_string(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": 123, "stages": []}
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert any("string" in e.lower() for e in errors)

    def test_stages_not_list(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1", "stages": "not_a_list"}
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert any("list" in e.lower() for e in errors)

    def test_invalid_trigger(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1", "stages": [], "triggers": ["invalid_trigger"]}
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert any("trigger" in e.lower() for e in errors)

    def test_valid_triggers(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = _minimal_config()
        config["triggers"] = ["push", "pull_request", "manual", "schedule"]
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is True, errors

    def test_empty_name_rejected(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = _minimal_config()
        config["name"] = "  "
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert "Pipeline name cannot be empty" in errors

    def test_empty_stage_list_rejected(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        is_valid, errors = mgr.validate_pipeline_config({"name": "p1", "stages": []})
        assert is_valid is False
        assert errors == ["Pipeline must define at least one stage"]

    def test_triggers_not_list(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1", "stages": [], "triggers": "push"}
        is_valid, _errors = mgr.validate_pipeline_config(config)
        assert is_valid is False

    def test_invalid_timeout(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1", "stages": [], "timeout": -1}
        is_valid, errors = mgr.validate_pipeline_config(config)
        assert is_valid is False
        assert any("timeout" in e.lower() for e in errors)

    def test_zero_timeout(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1", "stages": [], "timeout": 0}
        is_valid, _errors = mgr.validate_pipeline_config(config)
        assert is_valid is False

    def test_string_timeout(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        config = {"name": "p1", "stages": [], "timeout": "fast"}
        is_valid, _errors = mgr.validate_pipeline_config(config)
        assert is_valid is False


@pytest.mark.unit
class TestValidateStageConfig:
    """Tests for _validate_stage_config."""

    def test_valid_stage(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "build", "jobs": [{"name": "j1", "commands": ["echo hi"]}]}
        errors = mgr._validate_stage_config(stage, 0)
        assert errors == []

    def test_missing_stage_name(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"jobs": [{"name": "j1", "commands": ["echo"]}]}
        errors = mgr._validate_stage_config(stage, 0)
        assert any("name" in e.lower() for e in errors)

    def test_stage_name_not_string(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": 42, "jobs": [{"name": "j1", "commands": ["echo"]}]}
        errors = mgr._validate_stage_config(stage, 0)
        assert any("string" in e.lower() for e in errors)

    def test_missing_jobs(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "build"}
        errors = mgr._validate_stage_config(stage, 0)
        assert any("jobs" in e.lower() for e in errors)

    def test_jobs_not_list(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "build", "jobs": "not_a_list"}
        errors = mgr._validate_stage_config(stage, 0)
        assert any("list" in e.lower() for e in errors)

    def test_invalid_dependencies_type(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {
            "name": "build",
            "jobs": [{"name": "j1", "commands": ["echo"]}],
            "dependencies": "not_a_list",
        }
        errors = mgr._validate_stage_config(stage, 0)
        assert any("dependencies" in e.lower() for e in errors)


@pytest.mark.unit
class TestValidateJobConfig:
    """Tests for _validate_job_config."""

    def test_valid_job(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "build", "commands": ["echo hi"]}
        errors = mgr._validate_job_config(job, 0, 0)
        assert errors == []

    def test_missing_job_name(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"commands": ["echo hi"]}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("name" in e.lower() for e in errors)

    def test_job_name_not_string(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": 99, "commands": ["echo hi"]}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("string" in e.lower() for e in errors)

    def test_missing_commands(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "j1"}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("commands" in e.lower() for e in errors)

    def test_commands_not_list(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "j1", "commands": "echo hi"}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("list" in e.lower() for e in errors)

    def test_empty_commands(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "j1", "commands": []}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("empty" in e.lower() for e in errors)

    def test_invalid_timeout(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "j1", "commands": ["echo"], "timeout": -5}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("timeout" in e.lower() for e in errors)

    def test_invalid_retry_count(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "j1", "commands": ["echo"], "retry_count": -1}
        errors = mgr._validate_job_config(job, 0, 0)
        assert any("retry" in e.lower() for e in errors)

    def test_valid_optional_fields(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = {"name": "j1", "commands": ["echo"], "timeout": 60, "retry_count": 3}
        errors = mgr._validate_job_config(job, 0, 0)
        assert errors == []


@pytest.mark.unit
class TestSubstituteVariables:
    """Tests for _substitute_variables."""

    def test_curly_brace_substitution(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr._substitute_variables("echo ${VERSION}", {"VERSION": "2.0"})
        assert result == "echo 2.0"

    def test_dollar_sign_substitution(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr._substitute_variables("echo $VERSION", {"VERSION": "2.0"})
        assert result == "echo 2.0"

    def test_multiple_variables(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr._substitute_variables(
            "${APP}-${ENV}", {"APP": "myapp", "ENV": "prod"}
        )
        assert result == "myapp-prod"

    def test_no_variables(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr._substitute_variables("echo hello", {})
        assert result == "echo hello"

    def test_unmatched_variable_left_as_is(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr._substitute_variables("echo ${MISSING}", {"OTHER": "val"})
        assert "${MISSING}" in result


@pytest.mark.unit
class TestGetPipelineStatus:
    """Tests for get_pipeline_status and list_pipelines."""

    def test_get_existing(self, tmp_path):
        config = _minimal_config()
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.get_pipeline_status("test_pipeline")
        assert result is not None
        assert result.name == "test_pipeline"

    def test_get_nonexistent(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr.get_pipeline_status("does_not_exist")
        assert result is None

    def test_list_pipelines_empty(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr.list_pipelines() == []

    def test_list_pipelines_multiple(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        for name in ["alpha", "beta", "gamma"]:
            cfg = {"name": name, "stages": []}
            p = _write_config(tmp_path, cfg, f"{name}.json")
            mgr.create_pipeline(p)
        pipelines = mgr.list_pipelines()
        assert len(pipelines) == 3
        names = {p.name for p in pipelines}
        assert names == {"alpha", "beta", "gamma"}


@pytest.mark.unit
class TestCancelPipeline:
    """Tests for cancel_pipeline."""

    def test_cancel_no_active_execution(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr.cancel_pipeline("nonexistent") is False

    def test_cancel_with_active_execution(self, tmp_path):
        """When there is an active execution entry, cancel returns True and sets CANCELLED."""
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        # Register a pipeline first
        config = _minimal_config()
        path = _write_config(tmp_path, config)
        mgr.create_pipeline(path)

        async def _run_cancel():
            async def _dummy():
                await asyncio.sleep(100)

            task = asyncio.create_task(_dummy())
            mgr.active_executions["test_pipeline"] = task
            result = mgr.cancel_pipeline("test_pipeline")
            assert result is True
            assert mgr.pipelines["test_pipeline"].status == PipelineStatus.CANCELLED
            # Let the event loop process the cancellation
            try:
                await task
            except asyncio.CancelledError:
                pass
            assert task.cancelled() or task.cancelling() > 0

        asyncio.run(_run_cancel())


@pytest.mark.unit
class TestConditionalStageExecution:
    """Tests for conditional_stage_execution."""

    def test_no_conditions_returns_true(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "build"}
        assert mgr.conditional_stage_execution(stage, {}) is True

    def test_branch_condition_match(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "deploy", "conditions": {"branch": "main"}}
        assert mgr.conditional_stage_execution(stage, {"branch": "main"}) is True

    def test_branch_condition_no_match(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "deploy", "conditions": {"branch": "main"}}
        assert mgr.conditional_stage_execution(stage, {"branch": "develop"}) is False

    def test_branch_wildcard(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "deploy", "conditions": {"branch": "release/*"}}
        assert mgr.conditional_stage_execution(stage, {"branch": "release/1.0"}) is True
        assert mgr.conditional_stage_execution(stage, {"branch": "feature/x"}) is False

    def test_environment_condition_match(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {
            "name": "deploy",
            "conditions": {"environment": {"CI": "true"}},
        }
        assert mgr.conditional_stage_execution(stage, {"env_CI": "true"}) is True

    def test_environment_condition_no_match(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {
            "name": "deploy",
            "conditions": {"environment": {"CI": "true"}},
        }
        assert mgr.conditional_stage_execution(stage, {"env_CI": "false"}) is False

    def test_custom_condition_failure(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "notify", "conditions": {"custom": "on failure"}}
        assert (
            mgr.conditional_stage_execution(stage, {"has_previous_failures": True})
            is True
        )

    def test_custom_condition_success(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "notify", "conditions": {"custom": "on success"}}
        assert (
            mgr.conditional_stage_execution(stage, {"has_previous_failures": False})
            is True
        )


@pytest.mark.unit
class TestMatchesPattern:
    """Tests for _matches_pattern."""

    def test_exact_match(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr._matches_pattern("main", "main") is True

    def test_wildcard(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr._matches_pattern("release/1.0", "release/*") is True

    def test_no_match(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr._matches_pattern("feature/x", "main") is False

    def test_question_mark(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr._matches_pattern("v1", "v?") is True
        assert mgr._matches_pattern("v10", "v?") is False


@pytest.mark.unit
class TestGeneratePipelineVisualization:
    """Tests for generate_pipeline_visualization."""

    def test_empty_pipeline(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = Pipeline(name="empty")
        viz = mgr.generate_pipeline_visualization(pipeline)
        assert "graph TD" in viz

    def test_single_stage_with_jobs(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = PipelineJob(name="compile", commands=["echo"])
        stage = PipelineStage(name="build", jobs=[job])
        pipeline = Pipeline(name="test", stages=[stage])
        viz = mgr.generate_pipeline_visualization(pipeline)
        assert "stage_build" in viz
        assert "job_compile" in viz
        assert "-->" in viz

    def test_stage_dependencies_in_viz(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        s1 = PipelineStage(name="build", jobs=[])
        s2 = PipelineStage(name="test", dependencies=["build"], jobs=[])
        pipeline = Pipeline(name="test", stages=[s1, s2])
        viz = mgr.generate_pipeline_visualization(pipeline)
        assert "stage_build --> stage_test" in viz

    def test_job_dependencies_in_viz(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        j1 = PipelineJob(name="compile", commands=["echo"])
        j2 = PipelineJob(name="link", commands=["echo"], dependencies=["compile"])
        stage = PipelineStage(name="build", jobs=[j1, j2])
        pipeline = Pipeline(name="test", stages=[stage])
        viz = mgr.generate_pipeline_visualization(pipeline)
        assert "job_compile --> job_link" in viz


@pytest.mark.unit
class TestGetStageDependencies:
    """Tests for get_stage_dependencies."""

    def test_no_deps(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [{"name": "build"}, {"name": "test"}]
        deps = mgr.get_stage_dependencies(stages)
        assert deps == {"build": [], "test": []}

    def test_with_deps(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [
            {"name": "build", "dependencies": []},
            {"name": "test", "dependencies": ["build"]},
        ]
        deps = mgr.get_stage_dependencies(stages)
        assert deps["test"] == ["build"]

    def test_empty_list(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        deps = mgr.get_stage_dependencies([])
        assert deps == {}


@pytest.mark.unit
class TestValidateStageDependencies:
    """Tests for validate_stage_dependencies."""

    def test_valid_linear(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [
            {"name": "build", "dependencies": []},
            {"name": "test", "dependencies": ["build"]},
            {"name": "deploy", "dependencies": ["test"]},
        ]
        is_valid, errors = mgr.validate_stage_dependencies(stages)
        assert is_valid is True
        assert errors == []

    def test_missing_dependency(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [
            {"name": "test", "dependencies": ["build"]},
        ]
        is_valid, errors = mgr.validate_stage_dependencies(stages)
        assert is_valid is False
        assert any("missing" in e.lower() for e in errors)

    def test_self_dependency(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [
            {"name": "build", "dependencies": ["build"]},
        ]
        is_valid, errors = mgr.validate_stage_dependencies(stages)
        assert is_valid is False
        assert any("itself" in e.lower() for e in errors)

    def test_cycle_detection(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [
            {"name": "a", "dependencies": ["b"]},
            {"name": "b", "dependencies": ["a"]},
        ]
        is_valid, errors = mgr.validate_stage_dependencies(stages)
        assert is_valid is False
        assert any("cycle" in e.lower() for e in errors)

    def test_no_deps_valid(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [{"name": "a"}, {"name": "b"}]
        is_valid, _errors = mgr.validate_stage_dependencies(stages)
        assert is_valid is True

    @pytest.mark.parametrize(
        ("stage", "error"),
        [
            ({"jobs": []}, "Stage 0: Missing required field 'name'"),
            (
                {"name": "build", "dependencies": [{}]},
                "Stage 0: Dependencies must be stage names",
            ),
        ],
    )
    def test_invalid_graph_fields(self, tmp_path, stage, error):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        assert mgr.validate_stage_dependencies([stage]) == (False, [error])


@pytest.mark.unit
class TestOptimizePipelineSchedule:
    """Tests for optimize_pipeline_schedule and _calculate_execution_levels."""

    def test_all_independent(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        s1 = PipelineStage(name="a", jobs=[])
        s2 = PipelineStage(name="b", jobs=[])
        s3 = PipelineStage(name="c", jobs=[])
        pipeline = Pipeline(name="test", stages=[s1, s2, s3])
        opt = mgr.optimize_pipeline_schedule(pipeline)
        assert opt["parallel_stages"] == 3
        assert opt["sequential_chains"] == 0
        assert opt["estimated_parallelism"] == 3
        assert len(opt["execution_levels"]) == 1

    def test_linear_chain(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        s1 = PipelineStage(name="a", jobs=[])
        s2 = PipelineStage(name="b", dependencies=["a"], jobs=[])
        s3 = PipelineStage(name="c", dependencies=["b"], jobs=[])
        pipeline = Pipeline(name="test", stages=[s1, s2, s3])
        opt = mgr.optimize_pipeline_schedule(pipeline)
        assert opt["parallel_stages"] == 1
        assert opt["sequential_chains"] == 2
        assert len(opt["execution_levels"]) == 3

    def test_diamond(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        s1 = PipelineStage(name="start", jobs=[])
        s2 = PipelineStage(name="left", dependencies=["start"], jobs=[])
        s3 = PipelineStage(name="right", dependencies=["start"], jobs=[])
        s4 = PipelineStage(name="end", dependencies=["left", "right"], jobs=[])
        pipeline = Pipeline(name="test", stages=[s1, s2, s3, s4])
        opt = mgr.optimize_pipeline_schedule(pipeline)
        levels = opt["execution_levels"]
        assert len(levels) == 3
        assert levels[0] == ["start"]
        assert sorted(levels[1]) == ["left", "right"]
        assert levels[2] == ["end"]

    def test_optimization_suggestions(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        s1 = PipelineStage(name="a", jobs=[])
        s2 = PipelineStage(name="b", jobs=[])
        pipeline = Pipeline(name="test", stages=[s1, s2])
        opt = mgr.optimize_pipeline_schedule(pipeline)
        assert len(opt["optimization_suggestions"]) > 0

    def test_empty_pipeline_optimization(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = Pipeline(name="empty")
        opt = mgr.optimize_pipeline_schedule(pipeline)
        assert opt["parallel_stages"] == 0
        assert opt["estimated_parallelism"] == 0
        assert opt["execution_levels"] == []


@pytest.mark.unit
class TestSavePipelineConfig:
    """Tests for save_pipeline_config (JSON and YAML round-trip)."""

    def test_save_json(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr._parse_pipeline_config(_multi_stage_config())
        out_path = str(tmp_path / "out.json")
        mgr.save_pipeline_config(pipeline, out_path)
        with open(out_path) as f:
            saved = json.load(f)
        assert saved["name"] == "multi_stage"
        assert len(saved["stages"]) == 3
        assert saved["stages"][0]["jobs"][0]["name"] == "compile"

    def test_save_yaml(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr._parse_pipeline_config(_minimal_config())
        out_path = str(tmp_path / "out.yaml")
        mgr.save_pipeline_config(pipeline, out_path)
        with open(out_path) as f:
            saved = yaml.safe_load(f)
        assert saved["name"] == "test_pipeline"

    def test_save_yml_extension(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr._parse_pipeline_config(_minimal_config())
        out_path = str(tmp_path / "out.yml")
        mgr.save_pipeline_config(pipeline, out_path)
        with open(out_path) as f:
            saved = yaml.safe_load(f)
        assert saved["name"] == "test_pipeline"

    def test_round_trip_json(self, tmp_path):
        """Save then reload produces equivalent pipeline."""
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        original_config = _multi_stage_config()
        pipeline = mgr._parse_pipeline_config(original_config)
        out_path = str(tmp_path / "roundtrip.json")
        mgr.save_pipeline_config(pipeline, out_path)
        reloaded = mgr.create_pipeline(out_path)
        assert reloaded.name == pipeline.name
        assert len(reloaded.stages) == len(pipeline.stages)
        for orig, loaded in zip(pipeline.stages, reloaded.stages, strict=False):
            assert orig.name == loaded.name
            assert len(orig.jobs) == len(loaded.jobs)

    def test_round_trip_yaml(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        pipeline = mgr._parse_pipeline_config(_multi_stage_config())
        out_path = str(tmp_path / "roundtrip.yaml")
        mgr.save_pipeline_config(pipeline, out_path)
        reloaded = mgr.create_pipeline(out_path)
        assert reloaded.name == pipeline.name
        assert len(reloaded.stages) == len(pipeline.stages)


@pytest.mark.unit
class TestParallelPipelineExecution:
    """Tests for parallel_pipeline_execution.

    Previously these tests were xfail due to two source bugs:
    1. concurrent.futures.wait received dict_values instead of list (fixed)
    2. min(0, 4) = 0 crashed ThreadPoolExecutor with empty stages (fixed)
    """

    def test_single_stage_completes(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = _minimal_config()["stages"]
        result = mgr.parallel_pipeline_execution(stages)
        assert result["total_stages"] == 1
        assert result["completed_stages"] == 1
        assert result["failed_stages"] == 0
        assert "build" in result["stage_results"]
        assert result["stage_results"]["build"]["status"] == "completed"

    def test_independent_stages_parallel(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = [
            {"name": "a", "jobs": [{"name": "j1", "commands": ["echo a"]}]},
            {"name": "b", "jobs": [{"name": "j2", "commands": ["echo b"]}]},
        ]
        result = mgr.parallel_pipeline_execution(stages)
        assert result["total_stages"] == 2
        assert result["completed_stages"] == 2

    def test_dependent_stages(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stages = _multi_stage_config()["stages"][:2]
        result = mgr.parallel_pipeline_execution(stages)
        assert result["completed_stages"] == 2

    def test_empty_stages(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr.parallel_pipeline_execution([])
        assert result["total_stages"] == 0
        assert result["completed_stages"] == 0


@pytest.mark.unit
class TestExecuteStageParallel:
    """Tests for _execute_stage_parallel."""

    def test_basic_execution(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = _multi_stage_config()["stages"][0]
        result = mgr._execute_stage_parallel(stage)
        assert result["stage_name"] == "build"
        assert result["status"] == "completed"
        assert result["job_count"] == 2
        assert len(result["jobs"]) == 2
        assert all(job["status"] == "completed" for job in result["jobs"])

    def test_no_jobs(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        stage = {"name": "empty", "jobs": []}
        result = mgr._execute_stage_parallel(stage)
        assert result["status"] == "completed"
        assert result["job_count"] == 0

    @pytest.mark.parametrize(
        ("stage", "error"),
        [
            ({"name": "test"}, "Missing required field 'jobs'"),
            ({"jobs": []}, "Missing required field 'name'"),
            (
                {"name": "test", "jobs": [{"name": "check"}]},
                "Missing required field 'commands'",
            ),
            (None, "Stage must be a mapping"),
        ],
    )
    def test_invalid_stage_fails_in_worker(self, tmp_path, stage, error):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        result = mgr._execute_stage_parallel(stage)
        assert result["status"] == "failed"
        assert error in result["error"]

    def test_commandless_job_fails_even_when_called_directly(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        job = PipelineJob(name="check", commands=[])
        with pytest.raises(ValueError, match="Commands list cannot be empty"):
            asyncio.run(mgr._execute_job(job, {}))
        assert job.status is PipelineStatus.FAILURE


@pytest.mark.unit
class TestRunPipelineSync:
    """Tests for run_pipeline (synchronous) and run_pipeline_async."""

    def test_run_unknown_pipeline_raises(self, tmp_path):
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        with pytest.raises(ValueError, match="not found"):
            mgr.run_pipeline("nonexistent")

    def test_run_pipeline_with_echo(self, tmp_path):
        """Run a real pipeline with echo commands."""
        config = {
            "name": "echo_test",
            "stages": [
                {
                    "name": "greet",
                    "parallel": False,
                    "jobs": [
                        {
                            "name": "say_hello",
                            "commands": ["echo hello_world"],
                        }
                    ],
                }
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("echo_test")
        assert result.status == PipelineStatus.SUCCESS
        assert result.started_at is not None
        assert result.finished_at is not None
        assert result.duration >= 0
        assert result.stages[0].status == PipelineStatus.SUCCESS
        assert result.stages[0].jobs[0].status == PipelineStatus.SUCCESS
        assert "hello_world" in result.stages[0].jobs[0].output

    def test_run_pipeline_with_variables(self, tmp_path):
        """Variable substitution works end-to-end."""
        config = {
            "name": "var_test",
            "variables": {"GREETING": "default"},
            "stages": [
                {
                    "name": "greet",
                    "parallel": False,
                    "jobs": [
                        {
                            "name": "say",
                            "commands": ["echo ${GREETING}"],
                        }
                    ],
                }
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("var_test", variables={"GREETING": "overridden"})
        assert result.status == PipelineStatus.SUCCESS
        assert "overridden" in result.stages[0].jobs[0].output

    def test_run_pipeline_failing_command(self, tmp_path):
        """Pipeline with a failing command results in FAILURE status."""
        config = {
            "name": "fail_test",
            "stages": [
                {
                    "name": "fail_stage",
                    "parallel": False,
                    "jobs": [
                        {
                            "name": "bad_job",
                            "commands": ["exit 1"],
                        }
                    ],
                }
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("fail_test")
        assert result.status == PipelineStatus.FAILURE

    def test_run_pipeline_allow_failure(self, tmp_path):
        """Job with allow_failure=True does not fail the pipeline."""
        config = {
            "name": "allow_fail",
            "stages": [
                {
                    "name": "s1",
                    "allow_failure": True,
                    "parallel": False,
                    "jobs": [
                        {
                            "name": "j1",
                            "commands": ["exit 1"],
                            "allow_failure": True,
                        }
                    ],
                }
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("allow_fail")
        assert result.status == PipelineStatus.SUCCESS

    def test_run_pipeline_skips_unsatisfied_deps(self, tmp_path):
        """Stage with unsatisfied dependencies is skipped."""
        config = {
            "name": "skip_test",
            "stages": [
                {
                    "name": "depends_on_missing",
                    "dependencies": ["nonexistent_stage"],
                    "jobs": [
                        {
                            "name": "j1",
                            "commands": ["echo should_not_run"],
                        }
                    ],
                }
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("skip_test")
        assert result.stages[0].status == PipelineStatus.SKIPPED

    def test_run_pipeline_multi_stage_sequential(self, tmp_path):
        """Multi-stage pipeline with sequential jobs executes correctly."""
        config = {
            "name": "multi",
            "stages": [
                {
                    "name": "first",
                    "parallel": False,
                    "jobs": [{"name": "j1", "commands": ["echo stage1"]}],
                },
                {
                    "name": "second",
                    "dependencies": ["first"],
                    "parallel": False,
                    "jobs": [{"name": "j2", "commands": ["echo stage2"]}],
                },
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("multi")
        assert result.status == PipelineStatus.SUCCESS
        assert result.stages[0].status == PipelineStatus.SUCCESS
        assert result.stages[1].status == PipelineStatus.SUCCESS

    def test_run_pipeline_parallel_jobs(self, tmp_path):
        """Pipeline with parallel jobs in a stage."""
        config = {
            "name": "par_test",
            "stages": [
                {
                    "name": "parallel_stage",
                    "parallel": True,
                    "jobs": [
                        {"name": "j1", "commands": ["echo a"]},
                        {"name": "j2", "commands": ["echo b"]},
                        {"name": "j3", "commands": ["echo c"]},
                    ],
                }
            ],
        }
        path = _write_config(tmp_path, config)
        mgr = PipelineManager(workspace_dir=str(tmp_path / "ws"))
        mgr.create_pipeline(path)
        result = mgr.run_pipeline("par_test")
        assert result.status == PipelineStatus.SUCCESS
        for job in result.stages[0].jobs:
            assert job.status == PipelineStatus.SUCCESS


@pytest.mark.unit
def test_duplicate_stages_rejected_before_any_command(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    stages = [
        {
            "name": "test",
            "jobs": [{"name": "first", "commands": ["echo ran > started"]}],
        },
        {"name": "test", "jobs": [{"name": "second", "commands": ["exit 1"]}]},
        {
            "name": "deploy",
            "dependencies": ["test"],
            "jobs": [{"name": "ship", "commands": ["echo ran > deployed"]}],
        },
    ]
    config = {"name": "duplicates", "stages": stages}
    try:
        valid, errors = manager.validate_pipeline_config(config)
        assert not valid and any("unique" in error for error in errors)
        valid, errors = manager.validate_stage_dependencies(stages)
        assert not valid and any("unique" in error for error in errors)

        with pytest.raises(ValueError, match="Stage names must be unique"):
            manager.create_pipeline(config)
        assert manager.get_pipeline_status("duplicates") is None
        with pytest.raises(ValueError, match="Stage names must be unique"):
            manager.parallel_pipeline_execution(stages)
        assert not (tmp_path / "started").exists()
        assert not (tmp_path / "deployed").exists()
    finally:
        manager.executor.shutdown()


def _stages_with_markers(stage):
    """Detect work before an invalid stage and deployment after it."""
    return [
        {
            "name": "prepare",
            "jobs": [{"name": "setup", "commands": ["echo ran > started"]}],
        },
        stage,
        {
            "name": "deploy",
            "dependencies": [(stage or {}).get("name", "unnamed_stage")],
            "jobs": [{"name": "ship", "commands": ["echo ran > deployed"]}],
        },
    ]


def _assert_invalid_stages_rejected(manager, tmp_path, stages, error):
    """Check every input format and the parallel preflight before any work."""
    config = {"name": "invalid", "stages": stages}
    assert manager.validate_pipeline_config(config) == (False, [error])
    for source in (
        config,
        _write_config(tmp_path, config, "pipeline.json"),
        _write_config(tmp_path, config, "pipeline.yaml"),
    ):
        with pytest.raises(ValueError, match=error):
            manager.create_pipeline(source)
        assert manager.get_pipeline_status("invalid") is None
    with pytest.raises(ValueError, match=error):
        manager.parallel_pipeline_execution(stages)
    for marker in ("started", "partial", "deployed"):
        assert not (tmp_path / marker).exists()


@pytest.mark.unit
@pytest.mark.parametrize(
    "job",
    [
        {"name": "missing"},
        {"name": "empty", "commands": []},
        {"name": "string", "commands": "echo wrong"},
        {"name": "null", "commands": None},
        {"name": "blank", "commands": ["  "]},
        {"name": "mixed", "commands": ["echo ran > partial", 3]},
    ],
)
def test_invalid_job_blocks_all_scheduling(tmp_path, monkeypatch, job):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    stages = _stages_with_markers({"name": "test", "jobs": [job]})
    config = {"name": "invalid", "stages": stages}
    try:
        valid, errors = manager.validate_pipeline_config(config)
        assert not valid and any("command" in error.lower() for error in errors)
        with pytest.raises(ValueError, match="(?i)command"):
            manager.create_pipeline(config)
        assert manager.get_pipeline_status("invalid") is None
        with pytest.raises(ValueError, match="(?i)command"):
            manager.parallel_pipeline_execution(stages)
        for marker in ("started", "partial", "deployed"):
            assert not (tmp_path / marker).exists()
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize(
    ("stage", "error"),
    [
        ({"name": "test"}, "Stage 1: Missing required field 'jobs'"),
        (
            {"jobs": [{"name": "check", "commands": ["echo ran > partial"]}]},
            "Stage 1: Missing required field 'name'",
        ),
        (
            {"name": "test", "jobs": [{"commands": ["echo ran > partial"]}]},
            "Stage 1, Job 0: Missing required field 'name'",
        ),
        ({"name": "test", "jobs": {}}, "Stage 1: Jobs must be a list"),
        ({"name": "test", "jobs": [None]}, "Stage 1, Job 0: Job must be a mapping"),
        (
            {"name": "test", "jobs": [], "dependencies": [{}]},
            "Stage 1: Dependencies must be stage names",
        ),
        (None, "Stage 1: Stage must be a mapping"),
    ],
)
def test_invalid_stage_rejected_before_registration(
    tmp_path, monkeypatch, stage, error
):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    stages = _stages_with_markers(stage)
    try:
        _assert_invalid_stages_rejected(manager, tmp_path, stages, error)
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("level", ["stage", "job"])
@pytest.mark.parametrize("value", ["false", "true", "", 0, 1, None])
def test_non_boolean_allow_failure_rejected_before_work(
    tmp_path, monkeypatch, level, value
):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    job = {"name": "check", "commands": ["echo ran > partial && exit 1"]}
    stage = {"name": "test", "jobs": [job]}
    stages = _stages_with_markers(stage)
    target = stage if level == "stage" else job
    target["allow_failure"] = value
    prefix = "Stage 1" if level == "stage" else "Stage 1, Job 0"
    try:
        _assert_invalid_stages_rejected(
            manager, tmp_path, stages, f"{prefix}: allow_failure must be a boolean"
        )
        worker = manager._execute_stage_parallel(stage)
        assert worker["status"] == "failed"
        assert "allow_failure must be a boolean" in worker["error"]
        assert not (tmp_path / "partial").exists()

        # Editing a registered model must not bypass the same preflight.
        del target["allow_failure"]
        pipeline = manager.create_pipeline({"name": "ci", "stages": stages})
        check = pipeline.stages[1]
        edited = check if level == "stage" else check.jobs[0]
        edited.allow_failure = value
        result = manager.run_pipeline(pipeline.name)
        assert result.status is PipelineStatus.FAILURE
        assert all(item.start_time is None for item in result.stages)
        for marker in ("started", "partial", "deployed"):
            assert not (tmp_path / marker).exists()
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("parallel", [False, True])
@pytest.mark.parametrize(
    ("level", "allowed"),
    [
        ("omitted", False),
        ("stage", False),
        ("job", False),
        ("stage", True),
        ("job", True),
    ],
)
def test_allow_failure_requires_explicit_opt_in(
    tmp_path, monkeypatch, parallel, level, allowed
):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    job = {"name": "check", "commands": ["exit 1"]}
    stage = {"name": "test", "parallel": parallel, "jobs": [job]}
    if level == "stage":
        stage["allow_failure"] = allowed
    elif level == "job":
        job["allow_failure"] = allowed
    stages = _stages_with_markers(stage)
    config = {"name": "ci", "stages": stages}
    marker = tmp_path / "deployed"
    try:
        assert manager.validate_pipeline_config(config) == (True, [])
        pipeline = manager.create_pipeline(config)
        check = pipeline.stages[1]
        assert check.allow_failure is (level == "stage" and allowed)
        assert check.jobs[0].allow_failure is (level == "job" and allowed)
        result = manager.run_pipeline(pipeline.name)
        assert check.jobs[0].status is PipelineStatus.FAILURE
        assert result.status is check.status
        assert check.status is (
            PipelineStatus.SUCCESS if allowed else PipelineStatus.FAILURE
        )
        assert result.stages[2].status is (
            PipelineStatus.SUCCESS if allowed else PipelineStatus.SKIPPED
        )
        assert marker.exists() is allowed
        marker.unlink(missing_ok=True)

        summary = manager.parallel_pipeline_execution(stages)
        assert summary["completed_stages"] == (3 if allowed else 1)
        assert summary["failed_stages"] == (0 if allowed else 1)
        results = summary["stage_results"]
        assert results["test"]["jobs"][0]["status"] == "failed"
        assert results["test"]["status"] == ("completed" if allowed else "failed")
        assert results["deploy"]["status"] == ("completed" if allowed else "skipped")
        assert marker.exists() is allowed
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("invalid", ["duplicate", "commands"])
def test_run_rechecks_edited_stages_before_any_command(tmp_path, monkeypatch, invalid):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    config = _multi_stage_config()
    config["stages"][0]["jobs"][0]["commands"] = ["echo ran > started"]
    try:
        pipeline = manager.create_pipeline(config)
        if invalid == "duplicate":
            pipeline.stages[1].name = pipeline.stages[0].name
        else:
            pipeline.stages[1].jobs[0].commands = []
        result = manager.run_pipeline(pipeline.name)
        assert result.status is PipelineStatus.FAILURE
        assert all(stage.start_time is None for stage in result.stages)
        assert not (tmp_path / "started").exists()
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
def test_empty_stage_can_satisfy_a_dependency(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    stages = [
        {"name": "empty", "jobs": []},
        {
            "name": "deploy",
            "dependencies": ["empty"],
            "jobs": [{"name": "ship", "commands": ["echo ran > deployed"]}],
        },
    ]
    marker = tmp_path / "deployed"
    try:
        config = {"name": "ci", "stages": stages}
        assert manager.validate_pipeline_config(config) == (True, [])
        manager.create_pipeline(config)
        pipeline = manager.run_pipeline("ci")
        assert pipeline.status is PipelineStatus.SUCCESS
        assert pipeline.stages[0].status is PipelineStatus.SUCCESS
        assert marker.read_text().strip() == "ran"
        marker.unlink()
        result = manager.parallel_pipeline_execution(stages)
        assert result["completed_stages"] == 2
        assert result["stage_results"]["empty"]["jobs"] == []
        assert marker.read_text().strip() == "ran"
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("parallel", [False, True])
def test_retry_failure_blocks_transitive_dependents(tmp_path, monkeypatch, parallel):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    stages = [
        {
            "name": "test",
            "parallel": parallel,
            "jobs": [
                {
                    "name": "check",
                    "commands": ["echo attempt && exit 1", "echo wrong > later"],
                    "retry_count": 2,
                }
            ],
        },
        {
            "name": "build",
            "dependencies": ["test"],
            "jobs": [{"name": "make", "commands": ["echo wrong > build"]}],
        },
        {
            "name": "deploy",
            "dependencies": ["build"],
            "jobs": [{"name": "ship", "commands": ["echo wrong > deploy"]}],
        },
        {
            "name": "independent",
            "jobs": [{"name": "lint", "commands": ["echo ok > lint"]}],
        },
    ]
    try:
        manager.create_pipeline({"name": "ci", "stages": stages})
        pipeline = manager.run_pipeline("ci")
        assert pipeline.status is PipelineStatus.FAILURE
        check = pipeline.stages[0].jobs[0]
        assert check.status is PipelineStatus.FAILURE
        assert check.output.count("attempt") == 3
        assert check.retry_count == 2
        assert check.end_time is not None
        assert [stage.status for stage in pipeline.stages] == [
            PipelineStatus.FAILURE,
            PipelineStatus.SKIPPED,
            PipelineStatus.SKIPPED,
            PipelineStatus.SUCCESS,
        ]
        (tmp_path / "lint").unlink()

        summary = manager.parallel_pipeline_execution(stages)
        assert summary["completed_stages"] == 1
        assert summary["failed_stages"] == 1
        results = summary["stage_results"]
        assert results["test"]["jobs"][0]["status"] == "failed"
        assert results["build"]["status"] == results["deploy"]["status"] == "skipped"
        assert results["independent"]["status"] == "completed"
        assert (tmp_path / "lint").read_text().strip() == "ok"
        for name in ("later", "build", "deploy"):
            assert not (tmp_path / name).exists()
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
def test_retry_success_continues_with_next_command(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    command = (
        f'"{sys.executable}" -c "from pathlib import Path; '
        "p = Path('attempt'); first = not p.exists(); "
        'p.touch(); print(42); raise SystemExit(first)"'
    )
    job = PipelineJob(name="flaky", commands=[command, "echo done"], retry_count=1)
    try:
        asyncio.run(manager._execute_job(job, {}))
        assert job.status is PipelineStatus.SUCCESS
        assert job.output.split() == ["42", "42", "done"]
        assert job.retry_count == 1
    finally:
        manager.executor.shutdown()


@pytest.mark.unit
def test_parallel_pipeline_respects_environment_and_allowed_failure(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    manager = PipelineManager(workspace_dir=str(tmp_path / "ws"))
    stages = [
        {
            "name": "publish",
            "dependencies": ["optional"],
            "jobs": [
                {
                    "name": "write",
                    "environment": {"MESSAGE": "published"},
                    "commands": ["echo ${MESSAGE} > receipt"],
                }
            ],
        },
        {
            "name": "optional",
            "allow_failure": True,
            "parallel": False,
            "jobs": [{"name": "check", "commands": ["exit 1"]}],
        },
    ]
    try:
        summary = manager.parallel_pipeline_execution(stages)
        assert summary["completed_stages"] == 2
        assert summary["stage_results"]["optional"]["jobs"][0]["status"] == "failed"
        assert (tmp_path / "receipt").read_text().strip() == "published"
    finally:
        manager.executor.shutdown()
