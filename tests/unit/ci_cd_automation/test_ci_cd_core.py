"""Comprehensive unit tests for ci_cd_automation core data models, config logic,
and validation — covering ground NOT in test_ci_cd_automation.py or
test_pipeline_manager.py.

Focuses on:
- Deployment / Environment dataclass modeling and serialization
- DeploymentStatus / EnvironmentType enum completeness
- RollbackStrategy / RollbackPlan / RollbackExecution dataclasses
- AsyncPipelineResult edge cases
- Exception hierarchy with context metadata
- Dependency scan models (Vulnerability, ScanReport)
- Pipeline stage dependency resolution edge cases
- Rollout strategy config validation (canary, blue-green, rolling)
- PipelineMonitor multi-step metrics flow
- Pipeline config round-trip with deeply nested structures

Zero-mock policy: all tests use real objects and tmp_path for filesystem.
"""

import json
from datetime import datetime, timedelta

import pytest

from codomyrmex.ci_cd_automation.dependency_scan import (
    ScanReport,
    Vulnerability,
)
from codomyrmex.ci_cd_automation.deployment_orchestrator import (
    Deployment,
    DeploymentStatus,
    Environment,
    EnvironmentType,
)
from codomyrmex.ci_cd_automation.exceptions import (
    ArtifactError,
    BuildError,
    DeploymentError,
    PipelineError,
    RollbackError,
    StageError,
)
from codomyrmex.ci_cd_automation.pipeline.async_manager import (
    AsyncPipelineResult,
)
from codomyrmex.ci_cd_automation.pipeline.manager import PipelineManager
from codomyrmex.ci_cd_automation.pipeline.models import (
    Pipeline,
    PipelineJob,
    PipelineStage,
    PipelineStatus,
)
from codomyrmex.ci_cd_automation.pipeline.pipeline_monitor import (
    PipelineMonitor,
    PipelineReport,
    ReportType,
    generate_pipeline_reports,
    monitor_pipeline_health,
)
from codomyrmex.ci_cd_automation.rollback_manager import (
    RollbackExecution,
    RollbackManager,
    RollbackPlan,
    RollbackStep,
    RollbackStrategy,
)
from codomyrmex.exceptions import CodomyrmexError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_environment(**overrides) -> Environment:
    """Build an Environment with sensible defaults, overridden by kwargs."""
    defaults = {
        "name": "staging",
        "type": EnvironmentType.STAGING,
        "host": "staging.example.com",
        "port": 22,
        "user": "deploy",
    }
    defaults.update(overrides)
    return Environment(**defaults)


def _make_deployment(env: Environment | None = None, **overrides) -> Deployment:
    """Build a Deployment with sensible defaults."""
    if env is None:
        env = _make_environment()
    defaults = {
        "name": "app-v2",
        "version": "2.0.0",
        "environment": env,
        "artifacts": ["build/app.tar.gz"],
        "strategy": "rolling",
    }
    defaults.update(overrides)
    return Deployment(**defaults)


# ===========================================================================
# 1. DeploymentStatus / EnvironmentType enum completeness
# ===========================================================================


class TestDeploymentStatusEnum:
    """Verify every deployment status value is accessible and round-trips."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("member", "expected_value"),
        [
            ("PENDING", "pending"),
            ("RUNNING", "running"),
            ("SUCCESS", "success"),
            ("FAILURE", "failure"),
            ("ROLLED_BACK", "rolled_back"),
            ("CANCELLED", "cancelled"),
        ],
    )
    def test_deployment_status_values(self, member, expected_value):
        status = DeploymentStatus[member]
        assert status.value == expected_value
        assert DeploymentStatus(expected_value) is status

    @pytest.mark.unit
    def test_deployment_status_member_count(self):
        assert len(DeploymentStatus) == 10


class TestEnvironmentTypeEnum:
    """Verify every environment type value is accessible and round-trips."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("member", "expected_value"),
        [
            ("DEVELOPMENT", "development"),
            ("STAGING", "staging"),
            ("PRODUCTION", "production"),
            ("TESTING", "testing"),
        ],
    )
    def test_environment_type_values(self, member, expected_value):
        et = EnvironmentType[member]
        assert et.value == expected_value
        assert EnvironmentType(expected_value) is et

    @pytest.mark.unit
    def test_environment_type_member_count(self):
        assert len(EnvironmentType) == 4


# ===========================================================================
# 2. Environment dataclass modelling
# ===========================================================================


class TestEnvironmentDataclass:
    """Tests for the Environment dataclass beyond basic creation."""

    @pytest.mark.unit
    def test_environment_with_all_optional_fields(self):
        env = Environment(
            name="prod",
            type=EnvironmentType.PRODUCTION,
            host="prod.example.com",
            port=2222,
            user="root",
            key_path="/home/deploy/.ssh/id_rsa",
            docker_registry="registry.example.com",
            kubernetes_context="prod-cluster",
            variables={"APP_ENV": "production"},
            pre_deploy_hooks=["echo pre"],
            post_deploy_hooks=["echo post"],
            health_checks=[{"type": "http", "endpoint": "http://localhost/health"}],
        )
        d = env.to_dict()
        assert d["name"] == "prod"
        assert d["type"] == "production"
        assert d["port"] == 2222
        assert d["key_path"] == "/home/deploy/.ssh/id_rsa"
        assert d["docker_registry"] == "registry.example.com"
        assert d["kubernetes_context"] == "prod-cluster"
        assert d["variables"]["APP_ENV"] == "production"
        assert len(d["pre_deploy_hooks"]) == 1
        assert len(d["post_deploy_hooks"]) == 1
        assert len(d["health_checks"]) == 1

    @pytest.mark.unit
    def test_environment_defaults(self):
        env = Environment(
            name="dev",
            type=EnvironmentType.DEVELOPMENT,
            host="localhost",
        )
        assert env.port == 22
        assert env.user == "deploy"
        assert env.key_path is None
        assert env.docker_registry is None
        assert env.kubernetes_context is None
        assert env.variables == {}
        assert env.pre_deploy_hooks == []
        assert env.post_deploy_hooks == []
        assert env.health_checks == []


# ===========================================================================
# 3. Deployment dataclass modelling and serialization
# ===========================================================================


class TestDeploymentDataclass:
    """Tests for Deployment dataclass creation and to_dict round-trip."""

    @pytest.mark.unit
    def test_deployment_auto_created_at(self):
        dep = _make_deployment()
        assert dep.created_at is not None
        assert isinstance(dep.created_at, datetime)

    @pytest.mark.unit
    def test_deployment_to_dict_contains_all_keys(self):
        dep = _make_deployment()
        d = dep.to_dict()
        expected_keys = {
            "name",
            "version",
            "environment",
            "artifacts",
            "strategy",
            "timeout",
            "rollback_on_failure",
            "status",
            "created_at",
            "started_at",
            "finished_at",
            "duration",
            "logs",
            "metrics",
            "previous_version",
        }
        assert expected_keys == set(d.keys())

    @pytest.mark.unit
    def test_deployment_to_dict_nested_environment(self):
        env = _make_environment(
            name="prod", type=EnvironmentType.PRODUCTION, host="prod.example.com"
        )
        dep = _make_deployment(env=env)
        d = dep.to_dict()
        assert d["environment"]["name"] == "prod"
        assert d["environment"]["type"] == "production"

    @pytest.mark.unit
    @pytest.mark.parametrize("strategy", ["rolling", "blue_green", "canary"])
    def test_deployment_strategy_stored(self, strategy):
        dep = _make_deployment(strategy=strategy)
        assert dep.strategy == strategy
        assert dep.to_dict()["strategy"] == strategy

    @pytest.mark.unit
    def test_deployment_rollback_on_failure_default_true(self):
        dep = _make_deployment()
        assert dep.rollback_on_failure is True

    @pytest.mark.unit
    def test_deployment_rollback_on_failure_false(self):
        dep = _make_deployment(rollback_on_failure=False)
        assert dep.rollback_on_failure is False
        assert dep.to_dict()["rollback_on_failure"] is False


# ===========================================================================
# 4. Rollback dataclass and enum modelling
# ===========================================================================


class TestRollbackStrategyEnum:
    """Ensure all rollback strategy variants are accessible."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("member", "expected_value"),
        [
            ("IMMEDIATE", "immediate"),
            ("ROLLING", "rolling"),
            ("BLUE_GREEN", "blue_green"),
            ("CANARY", "canary"),
            ("MANUAL", "manual"),
        ],
    )
    def test_rollback_strategy_values(self, member, expected_value):
        rs = RollbackStrategy[member]
        assert rs.value == expected_value

    @pytest.mark.unit
    def test_rollback_strategy_member_count(self):
        assert len(RollbackStrategy) == 5


class TestRollbackPlanDataclass:
    """Tests for the RollbackPlan dataclass."""

    @pytest.mark.unit
    def test_rollback_plan_creation(self):
        step = RollbackStep(
            name="stop_services",
            description="Stop all services",
            action=lambda: None,
            timeout=60,
        )
        plan = RollbackPlan(
            deployment_id="deploy-123",
            strategy=RollbackStrategy.IMMEDIATE,
            steps=[step],
            created_at=datetime.now(),
            reason="Health check failed",
            estimated_duration=60,
            risk_level="high",
        )
        assert plan.deployment_id == "deploy-123"
        assert plan.strategy == RollbackStrategy.IMMEDIATE
        assert len(plan.steps) == 1
        assert plan.risk_level == "high"
        assert plan.estimated_duration == 60

    @pytest.mark.unit
    def test_rollback_plan_default_risk_level(self):
        plan = RollbackPlan(
            deployment_id="deploy-456",
            strategy=RollbackStrategy.ROLLING,
            steps=[],
            created_at=datetime.now(),
            reason="Test",
            estimated_duration=0,
        )
        assert plan.risk_level == "medium"


class TestRollbackExecutionDataclass:
    """Tests for the RollbackExecution dataclass."""

    @pytest.mark.unit
    def test_rollback_execution_defaults(self):
        exe = RollbackExecution(
            execution_id="rb-001",
            deployment_id="deploy-789",
            strategy=RollbackStrategy.CANARY,
            status="running",
            start_time=datetime.now(),
        )
        assert exe.end_time is None
        assert exe.current_step == 0
        assert exe.completed_steps == 0
        assert exe.failed_steps == 0
        assert exe.errors == []
        assert exe.warnings == []

    @pytest.mark.unit
    def test_rollback_execution_tracks_errors(self):
        exe = RollbackExecution(
            execution_id="rb-002",
            deployment_id="deploy-aaa",
            strategy=RollbackStrategy.IMMEDIATE,
            status="failed",
            start_time=datetime.now(),
            errors=["Step A timed out", "Step B failed"],
            failed_steps=2,
        )
        assert len(exe.errors) == 2
        assert exe.failed_steps == 2


# ===========================================================================
# 5. RollbackManager — plan creation and strategy-specific default steps
# ===========================================================================


class TestRollbackManagerPlanCreation:
    """Test RollbackManager.create_rollback_plan default step generation."""

    @pytest.mark.unit
    def test_immediate_strategy_default_steps(self, tmp_path):
        mgr = RollbackManager(workspace_dir=str(tmp_path))
        plan = mgr.create_rollback_plan(
            deployment_id="dep-imm",
            strategy=RollbackStrategy.IMMEDIATE,
            reason="Smoke test failed",
        )
        step_names = [s.name for s in plan.steps]
        assert "stop_services" in step_names
        assert "restore_backup" in step_names
        assert "restart_services" in step_names

    @pytest.mark.unit
    def test_rolling_strategy_default_steps(self, tmp_path):
        mgr = RollbackManager(workspace_dir=str(tmp_path))
        plan = mgr.create_rollback_plan(
            deployment_id="dep-roll",
            strategy=RollbackStrategy.ROLLING,
            reason="Increased error rate",
        )
        step_names = [s.name for s in plan.steps]
        assert "identify_healthy_instances" in step_names
        assert "rollback_instances" in step_names
        assert "validate_rollback" in step_names

    @pytest.mark.unit
    def test_canary_strategy_uses_generic_steps(self, tmp_path):
        mgr = RollbackManager(workspace_dir=str(tmp_path))
        plan = mgr.create_rollback_plan(
            deployment_id="dep-canary",
            strategy=RollbackStrategy.CANARY,
            reason="Canary failure",
        )
        step_names = [s.name for s in plan.steps]
        assert "prepare_rollback" in step_names
        assert "execute_rollback" in step_names
        assert "validate_rollback" in step_names

    @pytest.mark.unit
    def test_estimated_duration_is_sum_of_timeouts(self, tmp_path):
        mgr = RollbackManager(workspace_dir=str(tmp_path))
        plan = mgr.create_rollback_plan(
            deployment_id="dep-dur",
            strategy=RollbackStrategy.IMMEDIATE,
            reason="Test duration calc",
        )
        expected = sum(s.timeout for s in plan.steps)
        assert plan.estimated_duration == expected

    @pytest.mark.unit
    def test_plan_persisted_to_disk(self, tmp_path):
        mgr = RollbackManager(workspace_dir=str(tmp_path))
        mgr.create_rollback_plan(
            deployment_id="dep-persist",
            strategy=RollbackStrategy.ROLLING,
            reason="Persistence test",
        )
        plan_files = list((tmp_path / "rollback_plans").glob("plan_dep-persist_*.json"))
        assert len(plan_files) == 1
        data = json.loads(plan_files[0].read_text())
        assert data["deployment_id"] == "dep-persist"
        assert data["strategy"] == "rolling"


# ===========================================================================
# 6. AsyncPipelineResult edge cases
# ===========================================================================


class TestAsyncPipelineResultEdgeCases:
    """Edge cases for AsyncPipelineResult serialization."""

    @pytest.mark.unit
    def test_result_with_none_data_and_error(self):
        result = AsyncPipelineResult(
            pipeline_id="p-1",
            status=PipelineStatus.PENDING,
            message="Queued",
            data=None,
            error=None,
        )
        d = result.to_dict()
        assert d["data"] is None
        assert d["error"] is None

    @pytest.mark.unit
    def test_result_with_error_and_data(self):
        result = AsyncPipelineResult(
            pipeline_id="p-2",
            status=PipelineStatus.FAILURE,
            message="Partial failure",
            data={"partial": True},
            error="Stage 3 timed out",
        )
        d = result.to_dict()
        assert d["data"]["partial"] is True
        assert "timed out" in d["error"]

    @pytest.mark.unit
    def test_result_timestamp_is_utc_iso(self):
        result = AsyncPipelineResult(
            pipeline_id="p-3",
            status=PipelineStatus.SUCCESS,
            message="Done",
        )
        d = result.to_dict()
        # The timestamp field should be an ISO-format string
        ts = d["timestamp"]
        assert isinstance(ts, str)
        assert "T" in ts  # ISO 8601 marker


# ===========================================================================
# 7. Exception hierarchy with context metadata
# ===========================================================================


class TestExceptionHierarchy:
    """Test CI/CD exception classes carry context metadata."""

    @pytest.mark.unit
    def test_pipeline_error_context(self):
        err = PipelineError(
            "Build stage failed",
            pipeline_name="main-ci",
            stage="build",
        )
        assert "main-ci" in str(err) or err.context["pipeline_name"] == "main-ci"
        assert err.context["stage"] == "build"

    @pytest.mark.unit
    def test_build_error_context(self):
        err = BuildError(
            "Compilation failed",
            build_id="b-123",
            build_target="src/app",
            exit_code=2,
        )
        assert err.context["build_id"] == "b-123"
        assert err.context["build_target"] == "src/app"
        assert err.context["exit_code"] == 2

    @pytest.mark.unit
    def test_deployment_error_context(self):
        err = DeploymentError(
            "Deploy timed out",
            deployment_id="d-456",
            environment="production",
            target_version="3.0.0",
        )
        assert err.context["deployment_id"] == "d-456"
        assert err.context["environment"] == "production"
        assert err.context["target_version"] == "3.0.0"

    @pytest.mark.unit
    def test_artifact_error_context(self):
        err = ArtifactError(
            "Upload failed",
            artifact_name="app.tar.gz",
            artifact_version="1.2.3",
            registry="gcr.io/myproject",
        )
        assert err.context["artifact_name"] == "app.tar.gz"
        assert err.context["registry"] == "gcr.io/myproject"

    @pytest.mark.unit
    def test_stage_error_context(self):
        err = StageError(
            "Job failed in test stage",
            stage_name="test",
            job_name="integration_tests",
        )
        assert err.context["stage_name"] == "test"
        assert err.context["job_name"] == "integration_tests"

    @pytest.mark.unit
    def test_rollback_error_context(self):
        err = RollbackError(
            "Rollback failed",
            from_version="2.0.0",
            to_version="1.9.0",
        )
        assert err.context["from_version"] == "2.0.0"
        assert err.context["to_version"] == "1.9.0"


# ===========================================================================
# 8. Dependency scan models (Vulnerability, ScanReport)
# ===========================================================================


class TestVulnerabilityDataclass:
    """Test the Vulnerability dataclass."""

    @pytest.mark.unit
    def test_vulnerability_creation(self):
        vuln = Vulnerability(
            package="requests",
            version="2.25.0",
            cve_id="CVE-2023-32681",
            severity="high",
            summary="SSRF vulnerability",
            fixed_in="2.31.0",
        )
        assert vuln.package == "requests"
        assert vuln.severity == "high"

    @pytest.mark.unit
    def test_vulnerability_to_dict(self):
        vuln = Vulnerability(
            package="flask", version="1.0", cve_id="CVE-XXXX", severity="medium"
        )
        d = vuln.to_dict()
        assert d["package"] == "flask"
        assert d["severity"] == "medium"
        assert d["fixed_in"] == ""  # default

    @pytest.mark.unit
    def test_vulnerability_defaults(self):
        vuln = Vulnerability(package="numpy")
        assert vuln.version == ""
        assert vuln.cve_id == ""
        assert vuln.severity == "unknown"
        assert vuln.summary == ""
        assert vuln.fixed_in == ""


class TestScanReport:
    """Test the ScanReport dataclass."""

    @pytest.mark.unit
    def test_clean_report(self):
        report = ScanReport(packages_scanned=15)
        assert report.is_clean is True
        assert report.has_critical is False

    @pytest.mark.unit
    def test_report_with_critical_vulnerability(self):
        vuln = Vulnerability(package="openssl", severity="critical")
        report = ScanReport(
            packages_scanned=20,
            vulnerabilities=[vuln],
        )
        assert report.is_clean is False
        assert report.has_critical is True

    @pytest.mark.unit
    def test_report_count_by_severity(self):
        vulns = [
            Vulnerability(package="a", severity="high"),
            Vulnerability(package="b", severity="high"),
            Vulnerability(package="c", severity="low"),
        ]
        report = ScanReport(packages_scanned=10, vulnerabilities=vulns)
        counts = report.count_by_severity
        assert counts["high"] == 2
        assert counts["low"] == 1


# ===========================================================================
# 9. PipelineMonitor multi-step metrics flow
# ===========================================================================


class TestPipelineMonitorMetricsFlow:
    """Test the full start -> record -> finish monitoring lifecycle and persistence."""

    @pytest.mark.unit
    def test_full_monitoring_lifecycle(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        exec_id = monitor.start_monitoring("ci-main")

        monitor.record_stage_completion(exec_id, "build", success=True)
        monitor.record_stage_completion(exec_id, "test", success=True)
        monitor.record_stage_completion(exec_id, "deploy", success=False)

        monitor.record_job_completion(exec_id, "compile", success=True)
        monitor.record_job_completion(exec_id, "lint", success=True)
        monitor.record_job_completion(exec_id, "unit_tests", success=True)
        monitor.record_job_completion(exec_id, "integration", success=False)

        metrics = monitor.finish_monitoring(exec_id)

        assert metrics.pipeline_name == "ci-main"
        assert metrics.stage_count == 3
        assert metrics.job_count == 4
        assert metrics.error_count == 2  # 1 failed stage + 1 failed job
        assert metrics.success_rate == 50.0  # 2 out of 4 jobs succeeded

        # Metrics record persisted to disk and reflected accurately in generated report
        persisted_path = tmp_path / "pipeline_metrics" / f"metrics_{exec_id}.json"
        assert persisted_path.is_file()
        report = monitor.generate_report(exec_id, ReportType.EXECUTION)
        assert report.pipeline_name == "ci-main"
        assert report.stages_executed == 3
        assert report.jobs_executed == 4
        assert report.jobs_passed == 3
        assert report.jobs_failed == 1
        assert report.jobs_skipped == 0
        assert len(report.errors) == 2

    @pytest.mark.unit
    def test_record_to_nonexistent_execution_is_noop(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        # Should not raise, just log a warning
        monitor.record_stage_completion("nonexistent-id", "build", success=True)
        monitor.record_job_completion("nonexistent-id", "lint", success=True)

    @pytest.mark.unit
    def test_finish_nonexistent_execution_raises(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        with pytest.raises(CodomyrmexError):
            monitor.finish_monitoring("nonexistent-id")

    @pytest.mark.unit
    def test_generate_report_unknown_execution_raises(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        with pytest.raises(CodomyrmexError, match="No execution metrics found"):
            monitor.generate_report("unknown-exec-999", ReportType.EXECUTION)

        with pytest.raises(CodomyrmexError, match="No execution metrics found"):
            generate_pipeline_reports(
                execution_id="unknown-exec-999",
                report_types=[ReportType.EXECUTION],
                workspace_dir=str(tmp_path),
            )

    @pytest.mark.unit
    def test_generate_pipeline_reports_convenience(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        exec_id = monitor.start_monitoring("release-ci")
        monitor.record_stage_completion(exec_id, "build", success=True)
        monitor.record_stage_completion(exec_id, "verify", success=True)
        monitor.record_job_completion(exec_id, "wheel", success=True)
        monitor.record_job_completion(
            exec_id, "optional_bench", success=True, skipped=True
        )
        monitor.record_warning(exec_id, "Cache miss on dependency layer")
        monitor.finish_monitoring(
            exec_id,
            status="completed",
            artifacts=["dist/app.whl"],
        )

        # Fresh monitor inside generate_pipeline_reports loads persisted metrics
        reports = generate_pipeline_reports(
            execution_id=exec_id,
            report_types=[
                ReportType.EXECUTION,
                ReportType.PERFORMANCE,
                ReportType.QUALITY,
                ReportType.COMPLIANCE,
                ReportType.SUMMARY,
            ],
            workspace_dir=str(tmp_path),
        )
        assert set(reports.keys()) == {
            "execution",
            "performance",
            "quality",
            "compliance",
            "summary",
        }
        exec_report = reports["execution"]
        assert isinstance(exec_report, PipelineReport)
        assert exec_report.pipeline_name == "release-ci"
        assert exec_report.stages_executed == 2
        assert exec_report.jobs_executed == 2
        assert exec_report.jobs_passed == 1
        assert exec_report.jobs_failed == 0
        assert exec_report.jobs_skipped == 1
        assert exec_report.artifacts_created == ["dist/app.whl"]
        assert exec_report.warnings == ["Cache miss on dependency layer"]
        assert exec_report.metrics["report_type"] == "execution"
        assert reports["performance"].metrics["report_type"] == "performance"
        assert reports["performance"].metrics["avg_job_duration"] is not None
        assert reports["compliance"].metrics["has_warnings"] is True
        assert reports["compliance"].metrics["has_errors"] is False

        report_file = tmp_path / "pipeline_reports" / f"report_{exec_id}.json"
        assert report_file.is_file()
        saved = json.loads(report_file.read_text(encoding="utf-8"))
        assert saved["pipeline_name"] == "release-ci"
        assert saved["artifacts_created"] == ["dist/app.whl"]

    @pytest.mark.unit
    def test_success_rate_clamped_to_zero_when_errors_exceed_jobs(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        exec_id = monitor.start_monitoring("fragile-ci")
        monitor.record_stage_completion(
            exec_id, "prepare", success=False, error_message="missing env"
        )
        monitor.record_stage_completion(
            exec_id, "build", success=False, error_message="compile error"
        )
        monitor.record_job_completion(
            exec_id, "unit", success=False, error_message="exit 1"
        )

        metrics = monitor.finish_monitoring(exec_id, status="failed")
        assert metrics.error_count == 3
        assert metrics.job_count == 1
        assert metrics.success_rate == 0.0

        report = monitor.generate_report(exec_id)
        assert report.jobs_passed == 0
        assert report.jobs_failed == 1
        assert any("missing env" in err for err in report.errors)
        assert any("exit 1" in err for err in report.errors)

    @pytest.mark.unit
    def test_rapid_start_monitoring_produces_unique_ids(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        ids = [monitor.start_monitoring("rapid-ci") for _ in range(5)]
        assert len(set(ids)) == 5
        assert all("rapid-ci" in eid for eid in ids)

        for eid in ids:
            monitor.record_job_completion(eid, "step", success=True)
            monitor.finish_monitoring(eid)

        persisted = list(
            (tmp_path / "pipeline_metrics").glob("metrics_rapid-ci_*.json")
        )
        assert len(persisted) == 5

    @pytest.mark.unit
    def test_monitor_pipeline_health_convenience_and_states(self, tmp_path):
        # Unknown when no executions recorded
        unknown = monitor_pipeline_health("main-ci", workspace_dir=str(tmp_path))
        assert unknown["pipeline_name"] == "main-ci"
        assert unknown["status"] == "unknown"
        assert unknown["last_execution"] is None
        assert unknown["success_rate"] == 0.0
        assert unknown["average_duration"] == 0.0
        assert unknown["active_executions"] == 0
        assert unknown["recent_failures"] == []

        # Running when only active executions exist
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        active_id = monitor.start_monitoring("main-ci")
        running = monitor.get_pipeline_health("main-ci")
        assert running["status"] == "running"
        assert running["active_executions"] == 1
        assert running["last_execution"] is not None

        # Healthy once finished cleanly (verified from a fresh monitor instance)
        monitor.record_stage_completion(active_id, "build", success=True)
        monitor.record_job_completion(active_id, "compile", success=True)
        monitor.finish_monitoring(active_id, status="completed")

        healthy = monitor_pipeline_health("main-ci", workspace_dir=str(tmp_path))
        assert healthy["status"] == "healthy"
        assert healthy["success_rate"] == 100.0
        assert healthy["active_executions"] == 0
        assert healthy["recent_failures"] == []

        # Degraded when a subsequent execution partially fails (50% rate -> avg 75%)
        degraded_id = monitor.start_monitoring("main-ci")
        monitor.record_job_completion(degraded_id, "compile", success=True)
        monitor.record_job_completion(degraded_id, "lint", success=False)
        monitor.finish_monitoring(degraded_id, status="completed")

        degraded = monitor_pipeline_health("main-ci", workspace_dir=str(tmp_path))
        assert degraded["status"] == "degraded"
        assert degraded["success_rate"] == 75.0
        assert len(degraded["recent_failures"]) == 1
        assert degraded["recent_failures"][0]["execution_id"] == degraded_id

        # Unhealthy when latest execution fails with 0% success
        failed_id = monitor.start_monitoring("main-ci")
        monitor.record_job_completion(failed_id, "compile", success=False)
        monitor.finish_monitoring(failed_id, status="failed")

        unhealthy = monitor_pipeline_health("main-ci", workspace_dir=str(tmp_path))
        assert unhealthy["status"] == "unhealthy"
        assert len(unhealthy["recent_failures"]) == 2
        assert unhealthy["recent_failures"][0]["execution_id"] == failed_id

    @pytest.mark.unit
    def test_metrics_summary_empty_window_and_trends(self, tmp_path):
        monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        empty = monitor.get_metrics_summary(days=30)
        assert empty["period_days"] == 30
        assert empty["total_executions"] == 0
        assert empty["successful_executions"] == 0
        assert empty["failed_executions"] == 0
        assert empty["average_success_rate"] == 0.0
        assert empty["average_duration"] == 0.0
        assert empty["most_active_pipeline"] is None
        assert empty["trending_metrics"] == {
            "performance": "insufficient_data",
            "reliability": "insufficient_data",
        }

        # Persist real records across time: 1 outside 7-day window + 4 inside window
        now = datetime.now()
        records = [
            {
                "execution_id": "legacy_old_1",
                "pipeline_name": "legacy-ci",
                "status": "completed",
                "start_time": (now - timedelta(days=15, seconds=20)).isoformat(),
                "end_time": (now - timedelta(days=15)).isoformat(),
                "total_duration": 20.0,
                "stage_count": 1,
                "stages_passed": 1,
                "stages_failed": 0,
                "job_count": 1,
                "jobs_passed": 1,
                "jobs_failed": 0,
                "jobs_skipped": 0,
                "success_rate": 100.0,
                "error_count": 0,
                "warning_count": 0,
                "artifacts_created": [],
                "errors": [],
                "warnings": [],
            },
            {
                "execution_id": "app_1",
                "pipeline_name": "app-ci",
                "status": "failed",
                "start_time": (now - timedelta(days=4, seconds=60)).isoformat(),
                "end_time": (now - timedelta(days=4)).isoformat(),
                "total_duration": 60.0,
                "stage_count": 1,
                "stages_passed": 0,
                "stages_failed": 1,
                "job_count": 2,
                "jobs_passed": 1,
                "jobs_failed": 1,
                "jobs_skipped": 0,
                "success_rate": 0.0,
                "error_count": 2,
                "warning_count": 0,
                "artifacts_created": [],
                "errors": ["Stage 'test' failed", "Job 'pytest' failed"],
                "warnings": [],
            },
            {
                "execution_id": "app_2",
                "pipeline_name": "app-ci",
                "status": "completed",
                "start_time": (now - timedelta(days=3, seconds=40)).isoformat(),
                "end_time": (now - timedelta(days=3)).isoformat(),
                "total_duration": 40.0,
                "stage_count": 1,
                "stages_passed": 1,
                "stages_failed": 0,
                "job_count": 2,
                "jobs_passed": 1,
                "jobs_failed": 1,
                "jobs_skipped": 0,
                "success_rate": 50.0,
                "error_count": 1,
                "warning_count": 0,
                "artifacts_created": [],
                "errors": ["Job 'lint' failed"],
                "warnings": [],
            },
            {
                "execution_id": "app_3",
                "pipeline_name": "app-ci",
                "status": "completed",
                "start_time": (now - timedelta(days=2, seconds=20)).isoformat(),
                "end_time": (now - timedelta(days=2)).isoformat(),
                "total_duration": 20.0,
                "stage_count": 1,
                "stages_passed": 1,
                "stages_failed": 0,
                "job_count": 2,
                "jobs_passed": 2,
                "jobs_failed": 0,
                "jobs_skipped": 0,
                "success_rate": 100.0,
                "error_count": 0,
                "warning_count": 0,
                "artifacts_created": [],
                "errors": [],
                "warnings": [],
            },
            {
                "execution_id": "docs_1",
                "pipeline_name": "docs-ci",
                "status": "completed",
                "start_time": (now - timedelta(days=1, seconds=10)).isoformat(),
                "end_time": (now - timedelta(days=1)).isoformat(),
                "total_duration": 10.0,
                "stage_count": 1,
                "stages_passed": 1,
                "stages_failed": 0,
                "job_count": 1,
                "jobs_passed": 1,
                "jobs_failed": 0,
                "jobs_skipped": 0,
                "success_rate": 100.0,
                "error_count": 0,
                "warning_count": 0,
                "artifacts_created": [],
                "errors": [],
                "warnings": [],
            },
        ]
        for rec in records:
            metrics_file = (
                tmp_path / "pipeline_metrics" / f"metrics_{rec['execution_id']}.json"
            )
            metrics_file.write_text(json.dumps(rec), encoding="utf-8")

        fresh_monitor = PipelineMonitor(workspace_dir=str(tmp_path))
        summary = fresh_monitor.get_metrics_summary(days=7)
        assert summary["period_days"] == 7
        assert summary["total_executions"] == 4
        assert summary["successful_executions"] == 2
        assert summary["failed_executions"] == 2
        assert summary["average_success_rate"] == 62.5
        assert summary["average_duration"] == 32.5
        assert summary["most_active_pipeline"] == "app-ci"
        assert summary["trending_metrics"] == {
            "performance": "improving",
            "reliability": "improving",
        }


# ===========================================================================
# 10. Pipeline config round-trip with deeply nested structures
# ===========================================================================


class TestPipelineConfigRoundTrip:
    """Test save/load round-trip with complex nested pipeline configs."""

    @pytest.mark.unit
    def test_round_trip_complex_pipeline_json(self, tmp_path):
        """Build a pipeline object, save to JSON, reload, and verify."""
        mgr = PipelineManager(workspace_dir=str(tmp_path))

        # Build a complex pipeline programmatically
        pipeline = Pipeline(
            name="complex-ci",
            description="Multi-stage with env vars and artifacts",
            variables={"VERSION": "4.0.0", "REGION": "us-east-1"},
            triggers={"push": True},
            timeout=5400,
        )
        job1 = PipelineJob(
            name="compile",
            commands=["make build"],
            environment={"CC": "gcc"},
            artifacts=["build/*.o"],
            timeout=600,
            retry_count=2,
        )
        job2 = PipelineJob(
            name="lint",
            commands=["make lint"],
            allow_failure=True,
        )
        stage_build = PipelineStage(
            name="build",
            jobs=[job1, job2],
            environment={"BUILD_MODE": "release"},
            parallel=True,
        )
        stage_test = PipelineStage(
            name="test",
            jobs=[PipelineJob(name="unit", commands=["make test"])],
            dependencies=["build"],
            parallel=False,
        )
        pipeline.stages = [stage_build, stage_test]

        # Save
        out_path = str(tmp_path / "pipeline.json")
        mgr.save_pipeline_config(pipeline, out_path)

        # Reload
        loaded = mgr.create_pipeline(out_path)

        assert loaded.name == "complex-ci"
        assert loaded.description == "Multi-stage with env vars and artifacts"
        assert loaded.variables["VERSION"] == "4.0.0"
        assert loaded.timeout == 5400
        assert len(loaded.stages) == 2
        assert loaded.stages[0].name == "build"
        assert len(loaded.stages[0].jobs) == 2
        assert loaded.stages[0].jobs[0].retry_count == 2
        assert loaded.stages[0].jobs[1].allow_failure is True
        assert loaded.stages[1].dependencies == ["build"]

    @pytest.mark.unit
    def test_round_trip_complex_pipeline_yaml(self, tmp_path):
        """Build a pipeline, save to YAML, reload, verify."""
        mgr = PipelineManager(workspace_dir=str(tmp_path))

        pipeline = Pipeline(
            name="yaml-pipeline",
            description="YAML round-trip test",
            variables={"DEPLOY_TARGET": "k8s"},
        )
        stage = PipelineStage(
            name="deploy",
            jobs=[
                PipelineJob(
                    name="push-image",
                    commands=["docker push app:latest"],
                    environment={"REGISTRY": "gcr.io"},
                    artifacts=["image-digest.txt"],
                ),
            ],
            allow_failure=True,
        )
        pipeline.stages = [stage]

        out_path = str(tmp_path / "pipeline.yaml")
        mgr.save_pipeline_config(pipeline, out_path)

        loaded = mgr.create_pipeline(out_path)
        assert loaded.name == "yaml-pipeline"
        assert loaded.stages[0].allow_failure is True
        assert loaded.stages[0].jobs[0].environment["REGISTRY"] == "gcr.io"

    @pytest.mark.unit
    def test_pipeline_config_validation_rejects_non_string_name(self):
        mgr = PipelineManager()
        valid, errors = mgr.validate_pipeline_config({"name": 123, "stages": []})
        assert valid is False
        assert any("name must be a string" in e for e in errors)

    @pytest.mark.unit
    def test_pipeline_config_validation_rejects_negative_timeout(self):
        mgr = PipelineManager()
        valid, errors = mgr.validate_pipeline_config(
            {
                "name": "t",
                "stages": [],
                "timeout": -10,
            }
        )
        assert valid is False
        assert any("Timeout" in e for e in errors)

    @pytest.mark.unit
    @pytest.mark.parametrize("bad_trigger", ["cron", "webhook", "merge_request"])
    def test_pipeline_config_validation_rejects_invalid_triggers(self, bad_trigger):
        mgr = PipelineManager()
        valid, errors = mgr.validate_pipeline_config(
            {
                "name": "t",
                "stages": [],
                "triggers": [bad_trigger],
            }
        )
        assert valid is False
        assert any("Invalid trigger" in e for e in errors)


# ===========================================================================
# 11. Pipeline model status enum completeness
# ===========================================================================


class TestPipelineStatusEnums:
    """Ensure the shared pipeline status enum remains complete."""

    @pytest.mark.unit
    def test_status_enums_have_members(self):
        assert len(PipelineStatus) == 10

    @pytest.mark.unit
    def test_status_enums_share_same_values(self):
        expected = {
            "pending",
            "running",
            "success",
            "failure",
            "cancelled",
            "skipped",
            "queued",
            "created",
            "succeeded",
            "failed",
        }
        actual = {member.value for member in PipelineStatus}
        assert actual == expected

    @pytest.mark.unit
    def test_report_type_enum_values(self):
        expected = {"execution", "performance", "quality", "compliance", "summary"}
        actual = {member.value for member in ReportType}
        assert actual == expected
