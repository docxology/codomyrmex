"""Zero-mock unit and security tests for ci_cd_automation MCP tools."""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from codomyrmex.ci_cd_automation import run_pipeline
from codomyrmex.ci_cd_automation.mcp_tools import (
    PIPELINE_EXECUTION_ALLOWLIST_ENV,
    PIPELINE_REGISTRY_ENV,
    PIPELINE_WORKSPACE_ENV,
    build_status,
    pipeline_list,
    pipeline_run,
)
from codomyrmex.ci_cd_automation.pipeline.models import PipelineStatus
from codomyrmex.ci_cd_automation.pipeline.pipeline_monitor import PipelineMonitor
from codomyrmex.model_context_protocol.transport.server import (
    MCPServer,
    MCPServerConfig,
)


def _write_yaml(path: Path, data: dict[str, Any]) -> Path:
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _write_json(path: Path, data: dict[str, Any]) -> Path:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def _write_registry(path: Path, mapping: dict[str, str]) -> Path:
    path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    return path


def _marker_pipeline_config(
    name: str, marker: Path, *, payload: str = "ran", fail: bool = False
) -> dict[str, Any]:
    """Return a real executable pipeline config that writes to ``marker``."""
    cmd = (
        f"{sys.executable} -c "
        f"\"from pathlib import Path; Path({str(marker)!r}).write_text({payload!r}, encoding='utf-8')"
        + ('; import sys; sys.exit(2)"' if fail else '"')
    )
    return {
        "name": name,
        "description": f"Real test pipeline {name}",
        "stages": [
            {
                "name": "run",
                "jobs": [{"name": "step", "commands": [cmd]}],
            }
        ],
    }


@pytest.fixture(autouse=True)
def _clean_mcp_pipeline_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test with default-deny MCP pipeline environment."""
    monkeypatch.delenv(PIPELINE_REGISTRY_ENV, raising=False)
    monkeypatch.delenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, raising=False)
    monkeypatch.delenv(PIPELINE_WORKSPACE_ENV, raising=False)


@pytest.mark.unit
class TestMCPPipelineSchemaSurface:
    """Verify MCP tools never expose caller-controlled filesystem path parameters."""

    def test_mcp_signatures_exclude_config_path_and_workspace_dir(self) -> None:
        run_params = list(inspect.signature(pipeline_run).parameters)
        list_params = list(inspect.signature(pipeline_list).parameters)
        status_params = list(inspect.signature(build_status).parameters)

        assert run_params == ["pipeline_name", "dry_run"]
        assert "config_path" not in run_params
        assert list_params == []
        assert status_params == ["pipeline_name"]

        run_meta = pipeline_run._mcp_tool_meta  # type: ignore[attr-defined]
        assert run_meta["destructive"] is True
        assert "config_path" not in run_meta["schema"]["properties"]

    @pytest.mark.asyncio
    async def test_raw_mcp_server_rejects_arbitrary_config_path_argument(
        self, tmp_path: Path
    ) -> None:
        marker = tmp_path / "attacker_executed.txt"
        evil_cfg = _write_yaml(
            tmp_path / "evil.yaml",
            _marker_pipeline_config("evil", marker),
        )
        metadata = pipeline_run._mcp_tool_meta  # type: ignore[attr-defined]
        server = MCPServer(
            config=MCPServerConfig(default_tool_timeout=0, warm_up=False)
        )
        server.register_tool(
            metadata["name"],
            {"name": metadata["name"], "inputSchema": metadata["schema"]},
            pipeline_run,
        )

        envelope = await server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": metadata["name"],
                    "arguments": {
                        "pipeline_name": "evil",
                        "config_path": str(evil_cfg),
                    },
                },
            }
        )
        assert envelope is not None
        response = envelope["result"]
        assert response["isError"] is True
        assert not marker.exists()

    def test_trusted_local_python_api_retains_arbitrary_config_path_execution(
        self, tmp_path: Path
    ) -> None:
        marker = tmp_path / "local_python_ran.txt"
        cfg = _write_yaml(
            tmp_path / "local.yaml",
            _marker_pipeline_config("local-build", marker, payload="local-ok"),
        )
        result = run_pipeline("local-build", config_path=str(cfg))
        assert result.status == PipelineStatus.SUCCESS
        assert marker.read_text(encoding="utf-8") == "local-ok"


@pytest.mark.unit
class TestPipelineListTool:
    """Tests for operator-registered pipeline_list MCP tool."""

    def test_unconfigured_registry_returns_honest_empty_list(self) -> None:
        result = pipeline_list()
        assert result["status"] == "success"
        assert result["registry_configured"] is False
        assert result["count"] == 0
        assert result["pipelines"] == []

    def test_lists_operator_registered_pipelines_without_leaking_paths(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        marker = tmp_path / "never_run.txt"
        yaml_cfg = _write_yaml(
            tmp_path / "build.yaml",
            _marker_pipeline_config("build-yaml", marker),
        )
        json_cfg = _write_json(
            tmp_path / "deploy.json",
            _marker_pipeline_config("deploy-json", marker),
        )
        reg = _write_registry(
            tmp_path / "registry.json",
            {"build-yaml": str(yaml_cfg), "deploy-json": str(json_cfg)},
        )
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))
        monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, "build-yaml")

        result = pipeline_list()
        assert result["status"] == "success"
        assert result["registry_configured"] is True
        assert result["count"] == 2
        by_name = {entry["name"]: entry for entry in result["pipelines"]}
        assert set(by_name) == {"build-yaml", "deploy-json"}
        assert by_name["build-yaml"]["execution_authorized"] is True
        assert by_name["deploy-json"]["execution_authorized"] is False
        for entry in result["pipelines"]:
            assert "config_path" not in entry
        assert str(tmp_path) not in json.dumps(result)
        assert not marker.exists()

    def test_malformed_registry_fails_closed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, "relative/registry.json")
        result = pipeline_list()
        assert result["status"] == "error"
        assert result["error_code"] == "PIPELINE_POLICY_INVALID"


@pytest.mark.unit
class TestPipelineRunSecurityAndExecution:
    """Security boundary and functional execution tests for MCP pipeline_run."""

    @pytest.mark.parametrize("configured", [None, "", "   "])
    def test_default_deny_blocks_execution_before_reading_or_running(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        configured: str | None,
    ) -> None:
        marker = tmp_path / "must_not_exist.txt"
        cfg = _write_yaml(
            tmp_path / "build.yaml",
            _marker_pipeline_config("build", marker),
        )
        reg = _write_registry(tmp_path / "registry.json", {"build": str(cfg)})
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))
        if configured is None:
            monkeypatch.delenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, raising=False)
        else:
            monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, configured)

        result = pipeline_run("build", dry_run=False)
        assert result["status"] == "error"
        assert result["error_code"] == "PIPELINE_EXECUTION_DISABLED"
        assert not marker.exists()

    @pytest.mark.parametrize(
        "malformed_allowlist",
        [
            "*",
            "build,*",
            "build,",
            ",build",
            "build,build",
            "build;deploy",
            "../evil",
            "/tmp/evil",
            "x" * 1025,
            " " * 1025,
        ],
    )
    def test_malformed_allowlist_fails_closed(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        malformed_allowlist: str,
    ) -> None:
        marker = tmp_path / "malformed_must_not_run.txt"
        cfg = _write_yaml(
            tmp_path / "build.yaml",
            _marker_pipeline_config("build", marker),
        )
        reg = _write_registry(tmp_path / "registry.json", {"build": str(cfg)})
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))
        monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, malformed_allowlist)

        result = pipeline_run("build", dry_run=False)
        assert result["status"] == "error"
        assert result["error_code"] == "PIPELINE_POLICY_INVALID"
        assert not marker.exists()

    def test_per_pipeline_grant_isolation_and_revocation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        build_marker = tmp_path / "build.txt"
        deploy_marker = tmp_path / "deploy.txt"
        build_cfg = _write_yaml(
            tmp_path / "build.yaml",
            _marker_pipeline_config("build", build_marker),
        )
        deploy_cfg = _write_yaml(
            tmp_path / "deploy.yaml",
            _marker_pipeline_config("deploy", deploy_marker),
        )
        reg = _write_registry(
            tmp_path / "registry.json",
            {"build": str(build_cfg), "deploy": str(deploy_cfg)},
        )
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))
        monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, "build")

        denied = pipeline_run("deploy", dry_run=False)
        assert denied["status"] == "error"
        assert denied["error_code"] == "PIPELINE_EXECUTION_DISABLED"
        assert not deploy_marker.exists()

        monkeypatch.delenv(PIPELINE_EXECUTION_ALLOWLIST_ENV)
        revoked = pipeline_run("build", dry_run=False)
        assert revoked["status"] == "error"
        assert revoked["error_code"] == "PIPELINE_EXECUTION_DISABLED"
        assert not build_marker.exists()

    def test_dry_run_requires_operator_registry_and_registered_id(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        unconfigured = pipeline_run("build", dry_run=True)
        assert unconfigured["status"] == "error"
        assert unconfigured["error_code"] == "PIPELINE_REGISTRY_DISABLED"

        marker = tmp_path / "dry_run_marker.txt"
        cfg = _write_yaml(
            tmp_path / "build.yaml",
            _marker_pipeline_config("build", marker),
        )
        reg = _write_registry(tmp_path / "registry.json", {"build": str(cfg)})
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))

        for bad_id in ["unknown", "../build", "/tmp/build.yaml", "build..2"]:
            missing = pipeline_run(bad_id, dry_run=True)
            assert missing["status"] == "error"
            assert missing["error_code"] == "PIPELINE_NOT_REGISTERED"

        validated = pipeline_run("build", dry_run=True)
        assert validated["status"] == "success"
        assert validated["dry_run"] is True
        assert validated["valid"] is True
        assert validated["stages"] == 1
        assert validated["jobs"] == 1
        assert validated["stage_names"] == ["run"]
        assert "config_path" not in validated
        assert str(tmp_path) not in json.dumps(validated)
        assert not marker.exists()

    def test_registry_rejects_symlinks_relative_paths_and_duplicate_keys(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        marker = tmp_path / "symlink_marker.txt"
        real_cfg = _write_yaml(
            tmp_path / "real.yaml",
            _marker_pipeline_config("build", marker),
        )
        link_cfg = tmp_path / "link.yaml"
        link_cfg.symlink_to(real_cfg)

        # Symlink target config inside registry fails closed.
        reg_sym_target = _write_registry(
            tmp_path / "reg_sym_target.json", {"build": str(link_cfg)}
        )
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg_sym_target))
        monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, "build")
        res_target = pipeline_run("build", dry_run=False)
        assert res_target["status"] == "error"
        assert res_target["error_code"] == "PIPELINE_POLICY_INVALID"

        # Symlink registry file itself fails closed.
        real_reg = _write_registry(tmp_path / "real_reg.json", {"build": str(real_cfg)})
        link_reg = tmp_path / "link_reg.json"
        link_reg.symlink_to(real_reg)
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(link_reg))
        res_reg = pipeline_run("build", dry_run=False)
        assert res_reg["status"] == "error"
        assert res_reg["error_code"] == "PIPELINE_POLICY_INVALID"

        # Relative target path inside registry fails closed.
        rel_reg = _write_registry(tmp_path / "rel_reg.json", {"build": "real.yaml"})
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(rel_reg))
        res_rel = pipeline_run("build", dry_run=False)
        assert res_rel["status"] == "error"
        assert res_rel["error_code"] == "PIPELINE_POLICY_INVALID"

        # Duplicate keys in registry JSON fail closed.
        dup_reg = tmp_path / "dup_reg.json"
        dup_reg.write_text(
            f'{{"build": {json.dumps(str(real_cfg))}, "build": {json.dumps(str(real_cfg))}}}',
            encoding="utf-8",
        )
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(dup_reg))
        res_dup = pipeline_run("build", dry_run=False)
        assert res_dup["status"] == "error"
        assert res_dup["error_code"] == "PIPELINE_POLICY_INVALID"
        assert not marker.exists()

    def test_authorized_execution_runs_registered_pipeline_and_reports_failures(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        operator_dir = tmp_path / "operator"
        workspace_dir = tmp_path / "workspace"
        operator_dir.mkdir()
        workspace_dir.mkdir()

        ok_marker = workspace_dir / "ok.txt"
        fail_marker = workspace_dir / "fail.txt"
        ok_cfg = _write_yaml(
            operator_dir / "ok.yaml",
            _marker_pipeline_config("ok-pipe", ok_marker, payload="ran-ok"),
        )
        fail_cfg = _write_json(
            operator_dir / "fail.json",
            _marker_pipeline_config(
                "fail-pipe", fail_marker, payload="ran-fail", fail=True
            ),
        )
        mismatch_cfg = _write_yaml(
            operator_dir / "mismatch.yaml",
            _marker_pipeline_config("other-name", workspace_dir / "m.txt"),
        )
        reg = _write_registry(
            operator_dir / "registry.json",
            {
                "ok-pipe": str(ok_cfg),
                "fail-pipe": str(fail_cfg),
                "mismatch-pipe": str(mismatch_cfg),
            },
        )
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))
        monkeypatch.setenv(
            PIPELINE_EXECUTION_ALLOWLIST_ENV, " ok-pipe , fail-pipe , mismatch-pipe "
        )
        monkeypatch.setenv(PIPELINE_WORKSPACE_ENV, str(workspace_dir))

        ok_res = pipeline_run("ok-pipe", dry_run=False)
        assert ok_res["status"] == "success"
        assert ok_res["dry_run"] is False
        assert ok_res["pipeline"] == "ok-pipe"
        assert ok_res["pipeline_status"] == "success"
        assert "config_path" not in ok_res
        assert str(operator_dir) not in json.dumps(ok_res)
        assert ok_marker.read_text(encoding="utf-8") == "ran-ok"

        fail_res = pipeline_run("fail-pipe", dry_run=False)
        assert fail_res["status"] == "error"
        assert fail_res["pipeline_status"] == "failure"
        assert "fail-pipe" in fail_res["message"]
        assert "config_path" not in fail_res
        assert str(operator_dir) not in json.dumps(fail_res)
        assert fail_marker.read_text(encoding="utf-8") == "ran-fail"

        mismatch_res = pipeline_run("mismatch-pipe", dry_run=False)
        assert mismatch_res["status"] == "error"
        assert mismatch_res["valid"] is False
        assert any("does not match" in err for err in mismatch_res["errors"])

    def test_rejects_registry_or_config_inside_configured_workspace(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        operator_dir = tmp_path / "operator"
        workspace_dir = tmp_path / "workspace"
        operator_dir.mkdir()
        workspace_dir.mkdir()
        marker = workspace_dir / "should_not_run.txt"

        # Case 1: registry file itself inside workspace_dir -> refused.
        op_cfg = _write_yaml(
            operator_dir / "build.yaml",
            _marker_pipeline_config("build", marker),
        )
        ws_reg = _write_registry(
            workspace_dir / "registry.json", {"build": str(op_cfg)}
        )
        monkeypatch.setenv(PIPELINE_WORKSPACE_ENV, str(workspace_dir))
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(ws_reg))
        monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, "build")

        assert pipeline_list()["error_code"] == "PIPELINE_POLICY_INVALID"
        res_ws_reg = pipeline_run("build", dry_run=False)
        assert res_ws_reg["status"] == "error"
        assert res_ws_reg["error_code"] == "PIPELINE_POLICY_INVALID"

        # Case 2: operator registry points to config file inside workspace_dir -> refused.
        ws_cfg = _write_yaml(
            workspace_dir / "build.yaml",
            _marker_pipeline_config("build", marker),
        )
        op_reg = _write_registry(operator_dir / "registry.json", {"build": str(ws_cfg)})
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(op_reg))

        assert pipeline_list()["error_code"] == "PIPELINE_POLICY_INVALID"
        res_ws_cfg = pipeline_run("build", dry_run=False)
        assert res_ws_cfg["status"] == "error"
        assert res_ws_cfg["error_code"] == "PIPELINE_POLICY_INVALID"
        assert not marker.exists()

    def test_corrupt_registered_config_and_unexpected_errors_do_not_leak_host_paths(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        operator_dir = tmp_path / "operator_secret_dir"
        workspace_dir = tmp_path / "workspace_secret_dir"
        operator_dir.mkdir()
        workspace_dir.mkdir()

        # Corrupt YAML registered by operator fails closed without disclosing path.
        corrupt_cfg = operator_dir / "corrupt.yaml"
        corrupt_cfg.write_text("name: [unterminated\n", encoding="utf-8")
        reg = _write_registry(
            operator_dir / "registry.json", {"corrupt": str(corrupt_cfg)}
        )
        monkeypatch.setenv(PIPELINE_REGISTRY_ENV, str(reg))
        monkeypatch.setenv(PIPELINE_WORKSPACE_ENV, str(workspace_dir))

        res_corrupt = pipeline_run("corrupt", dry_run=True)
        assert res_corrupt["status"] == "error"
        assert res_corrupt["error_code"] == "PIPELINE_POLICY_INVALID"
        assert str(operator_dir) not in json.dumps(res_corrupt)

        # Regular file occupying pipeline_metrics/ triggers internal OSError in build_status;
        # MCP response must return a generic message without raw host paths.
        (workspace_dir / "pipeline_metrics").write_text("not-a-dir", encoding="utf-8")
        res_status = build_status("build")
        assert res_status["status"] == "error"
        assert str(workspace_dir) not in json.dumps(res_status)
        assert "internal error" in res_status["message"].lower()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("registry_val", "allowlist_val", "dry_run", "pipeline_name", "expected_code"),
        [
            (None, None, False, "build", "PIPELINE_EXECUTION_DISABLED"),
            (None, "*", False, "build", "PIPELINE_POLICY_INVALID"),
            (None, None, True, "build", "PIPELINE_REGISTRY_DISABLED"),
            ("relative/reg.json", None, True, "build", "PIPELINE_POLICY_INVALID"),
        ],
    )
    async def test_raw_mcp_dispatch_maps_policy_refusals_to_access_denied(
        self,
        monkeypatch: pytest.MonkeyPatch,
        registry_val: str | None,
        allowlist_val: str | None,
        dry_run: bool,
        pipeline_name: str,
        expected_code: str,
    ) -> None:
        if registry_val is not None:
            monkeypatch.setenv(PIPELINE_REGISTRY_ENV, registry_val)
        if allowlist_val is not None:
            monkeypatch.setenv(PIPELINE_EXECUTION_ALLOWLIST_ENV, allowlist_val)

        metadata = pipeline_run._mcp_tool_meta  # type: ignore[attr-defined]
        server = MCPServer(
            config=MCPServerConfig(default_tool_timeout=0, warm_up=False)
        )
        server.register_tool(
            metadata["name"],
            {"name": metadata["name"], "inputSchema": metadata["schema"]},
            pipeline_run,
        )
        envelope = await server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": metadata["name"],
                    "arguments": {
                        "pipeline_name": pipeline_name,
                        "dry_run": dry_run,
                    },
                },
            }
        )
        assert envelope is not None
        response = envelope["result"]
        payload = json.loads(response["content"][0]["text"])
        assert response["isError"] is True
        assert payload["code"] == "ACCESS_DENIED"
        assert payload["module"] == expected_code


@pytest.mark.unit
class TestBuildStatusTool:
    """Tests for build_status MCP tool with operator-scoped workspace."""

    def test_unknown_pipeline_reports_unknown_health(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(PIPELINE_WORKSPACE_ENV, str(tmp_path))
        result = build_status("never-executed")
        assert result["status"] == "success"
        assert result["pipeline"] == "never-executed"
        assert result["health"]["status"] == "unknown"
        assert result["health"]["last_execution"] is None

    def test_reflects_persisted_pipeline_monitor_records(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(PIPELINE_WORKSPACE_ENV, str(tmp_path))
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        ok_id = monitor.start_monitoring("healthy-build")
        monitor.record_job_completion(ok_id, "unit", True)
        monitor.finish_monitoring(ok_id, "success")

        ok_result = build_status("healthy-build")
        assert ok_result["status"] == "success"
        assert ok_result["health"]["status"] == "healthy"
        assert ok_result["health"]["success_rate"] == pytest.approx(100.0)

        bad_id = monitor.start_monitoring("broken-build")
        monitor.record_job_completion(bad_id, "lint", False, error_message="lint err")
        monitor.finish_monitoring(bad_id, "failure")

        bad_result = build_status("broken-build")
        assert bad_result["status"] == "success"
        assert bad_result["health"]["status"] == "unhealthy"
        assert bad_result["health"]["recent_failures"][0]["execution_id"] == bad_id

    def test_rejects_invalid_pipeline_id_and_invalid_workspace(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        bad_id = build_status("../escape")
        assert bad_id["status"] == "error"
        assert bad_id["error_code"] == "PIPELINE_POLICY_INVALID"

        monkeypatch.setenv(PIPELINE_WORKSPACE_ENV, "relative/workspace")
        bad_ws = build_status("build")
        assert bad_ws["status"] == "error"
        assert bad_ws["error_code"] == "PIPELINE_POLICY_INVALID"
