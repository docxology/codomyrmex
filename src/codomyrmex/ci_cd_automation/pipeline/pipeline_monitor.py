"""Pipeline Monitoring Module for Codomyrmex CI/CD Automation.

This module provides comprehensive pipeline monitoring, health checks,
and reporting capabilities for CI/CD pipelines.
"""

import itertools
import json
import os
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any

from codomyrmex.exceptions import CodomyrmexError
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)

_EXECUTION_COUNTER = itertools.count(1)
_SUCCESS_STATUSES = frozenset({"completed", "success"})


def _normalize_dt(dt: datetime) -> datetime:
    """Convert timezone-aware datetimes to naive local time for safe comparison."""
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON payload atomically to ``path`` using temp-file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            json.dump(payload, tmp_file, indent=2)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path is not None and os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


class ReportType(Enum):
    """Types of pipeline reports."""

    EXECUTION = "execution"
    PERFORMANCE = "performance"
    QUALITY = "quality"
    COMPLIANCE = "compliance"
    SUMMARY = "summary"


@dataclass
class PipelineMetrics:
    """Pipeline performance metrics."""

    pipeline_name: str
    total_duration: float
    stage_count: int
    job_count: int
    success_rate: float
    start_time: datetime
    end_time: datetime | None = None
    error_count: int = 0
    warning_count: int = 0


@dataclass
class PipelineReport:
    """Comprehensive pipeline execution report."""

    pipeline_name: str
    execution_id: str
    status: str
    start_time: datetime
    end_time: datetime | None
    duration: float | None
    stages_executed: int
    jobs_executed: int
    jobs_passed: int
    jobs_failed: int
    jobs_skipped: int
    artifacts_created: list[str]
    metrics: dict[str, Any]
    errors: list[str]
    warnings: list[str]


@dataclass
class _ExecutionRecord:
    """Internal execution state persisted alongside PipelineMetrics."""

    execution_id: str
    metrics: PipelineMetrics
    status: str = "running"
    stages_passed: int = 0
    stages_failed: int = 0
    jobs_passed: int = 0
    jobs_failed: int = 0
    jobs_skipped: int = 0
    artifacts_created: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize execution record for JSON persistence."""
        return {
            "execution_id": self.execution_id,
            "pipeline_name": self.metrics.pipeline_name,
            "status": self.status,
            "start_time": self.metrics.start_time.isoformat(),
            "end_time": (
                self.metrics.end_time.isoformat() if self.metrics.end_time else None
            ),
            "total_duration": self.metrics.total_duration,
            "stage_count": self.metrics.stage_count,
            "stages_passed": self.stages_passed,
            "stages_failed": self.stages_failed,
            "job_count": self.metrics.job_count,
            "jobs_passed": self.jobs_passed,
            "jobs_failed": self.jobs_failed,
            "jobs_skipped": self.jobs_skipped,
            "success_rate": self.metrics.success_rate,
            "error_count": self.metrics.error_count,
            "warning_count": self.metrics.warning_count,
            "artifacts_created": list(self.artifacts_created),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "_ExecutionRecord":
        """Deserialize execution record from JSON dict."""
        start_time = datetime.fromisoformat(data["start_time"])
        end_time_raw = data.get("end_time")
        end_time = datetime.fromisoformat(end_time_raw) if end_time_raw else None
        metrics = PipelineMetrics(
            pipeline_name=str(data["pipeline_name"]),
            total_duration=float(data.get("total_duration", 0.0)),
            stage_count=int(data.get("stage_count", 0)),
            job_count=int(data.get("job_count", 0)),
            success_rate=float(data.get("success_rate", 0.0)),
            start_time=start_time,
            end_time=end_time,
            error_count=int(data.get("error_count", 0)),
            warning_count=int(data.get("warning_count", 0)),
        )
        return cls(
            execution_id=str(data["execution_id"]),
            metrics=metrics,
            status=str(data.get("status", "completed")),
            stages_passed=int(data.get("stages_passed", 0)),
            stages_failed=int(data.get("stages_failed", 0)),
            jobs_passed=int(data.get("jobs_passed", 0)),
            jobs_failed=int(data.get("jobs_failed", 0)),
            jobs_skipped=int(data.get("jobs_skipped", 0)),
            artifacts_created=[str(a) for a in data.get("artifacts_created", [])],
            errors=[str(e) for e in data.get("errors", [])],
            warnings=[str(w) for w in data.get("warnings", [])],
        )


class PipelineMonitor:
    """Pipeline monitoring and reporting system."""

    def __init__(self, workspace_dir: str | None = None):
        """Initialize pipeline monitor.

        Args:
            workspace_dir: Directory for storing reports and metrics
        """
        self.workspace_dir = Path(workspace_dir) if workspace_dir else Path.cwd()
        self.reports_dir = self.workspace_dir / "pipeline_reports"
        self.metrics_dir = self.workspace_dir / "pipeline_metrics"
        self._ensure_directories()

        # In-memory metrics and execution record storage
        self._active_metrics: dict[str, PipelineMetrics] = {}
        self._active_details: dict[str, _ExecutionRecord] = {}
        self._completed_executions: dict[str, _ExecutionRecord] = {}
        self._reports: dict[str, PipelineReport] = {}

    def _ensure_directories(self) -> None:
        """Ensure required directories exist."""
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.metrics_dir.mkdir(parents=True, exist_ok=True)

    def _get_or_create_active_record(self, execution_id: str) -> _ExecutionRecord:
        """Return active detail record, initializing from _active_metrics if needed."""
        record = self._active_details.get(execution_id)
        if record is None:
            record = _ExecutionRecord(
                execution_id=execution_id,
                metrics=self._active_metrics[execution_id],
                status="running",
            )
            self._active_details[execution_id] = record
        return record

    def _load_record_from_file(self, path: Path) -> _ExecutionRecord | None:
        """Load one persisted execution record from disk, skipping corrupt files."""
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                return None
            return _ExecutionRecord.from_dict(data)
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Skipping invalid metrics file %s: %s", path, exc)
            return None

    def _get_execution_record(self, execution_id: str) -> _ExecutionRecord | None:
        """Look up an execution record across active memory, disk, and completed cache."""
        if execution_id in self._active_metrics:
            return self._get_or_create_active_record(execution_id)

        metrics_file = self.metrics_dir / f"metrics_{execution_id}.json"
        if metrics_file.is_file():
            record = self._load_record_from_file(metrics_file)
            if record is not None:
                self._completed_executions[execution_id] = record
                return record

        return self._completed_executions.get(execution_id)

    def _get_all_completed_records(self) -> list[_ExecutionRecord]:
        """Return all completed execution records from memory and disk."""
        records: dict[str, _ExecutionRecord] = dict(self._completed_executions)
        if self.metrics_dir.is_dir():
            for path in sorted(self.metrics_dir.glob("metrics_*.json")):
                record = self._load_record_from_file(path)
                if record is not None:
                    records[record.execution_id] = record
                    self._completed_executions[record.execution_id] = record
        return list(records.values())

    @staticmethod
    def _is_successful_execution(record: _ExecutionRecord) -> bool:
        """Return True when an execution finished cleanly with zero recorded errors."""
        return (
            record.status.lower() in _SUCCESS_STATUSES
            and record.metrics.error_count == 0
        )

    def start_monitoring(self, pipeline_name: str) -> str:
        """Start monitoring a pipeline execution.

        Args:
            pipeline_name: Name of the pipeline being monitored

        Returns:
            Collision-free execution ID for this monitoring session
        """
        timestamp = int(time.time())
        while True:
            seq = next(_EXECUTION_COUNTER)
            execution_id = f"{pipeline_name}_{timestamp}_{seq}"
            if (
                execution_id not in self._active_metrics
                and execution_id not in self._completed_executions
                and not (self.metrics_dir / f"metrics_{execution_id}.json").exists()
            ):
                break

        metrics = PipelineMetrics(
            pipeline_name=pipeline_name,
            total_duration=0.0,
            stage_count=0,
            job_count=0,
            success_rate=0.0,
            start_time=datetime.now(),
        )

        self._active_metrics[execution_id] = metrics
        self._active_details[execution_id] = _ExecutionRecord(
            execution_id=execution_id,
            metrics=metrics,
            status="running",
        )
        logger.info(
            "Started monitoring pipeline %s with execution ID %s",
            pipeline_name,
            execution_id,
        )

        return execution_id

    def record_stage_completion(
        self,
        execution_id: str,
        stage_name: str,
        success: bool,
        error_message: str | None = None,
    ) -> None:
        """Record completion of a pipeline stage.

        Args:
            execution_id: Execution ID from start_monitoring
            stage_name: Name of the completed stage
            success: Whether the stage completed successfully
            error_message: Optional error detail recorded when ``success`` is False
        """
        if execution_id not in self._active_metrics:
            logger.warning("No active metrics found for execution ID %s", execution_id)
            return

        metrics = self._active_metrics[execution_id]
        record = self._get_or_create_active_record(execution_id)
        metrics.stage_count += 1

        if success:
            record.stages_passed += 1
        else:
            metrics.error_count += 1
            record.stages_failed += 1
            msg = (
                f"Stage '{stage_name}' failed: {error_message}"
                if error_message
                else f"Stage '{stage_name}' failed"
            )
            record.errors.append(msg)

        logger.debug("Recorded stage completion: %s (success: %s)", stage_name, success)

    def record_job_completion(
        self,
        execution_id: str,
        job_name: str,
        success: bool,
        skipped: bool = False,
        error_message: str | None = None,
    ) -> None:
        """Record completion of a pipeline job.

        Args:
            execution_id: Execution ID from start_monitoring
            job_name: Name of the completed job
            success: Whether the job completed successfully
            skipped: Whether the job was skipped
            error_message: Optional error detail recorded when ``success`` is False
        """
        if execution_id not in self._active_metrics:
            logger.warning("No active metrics found for execution ID %s", execution_id)
            return

        metrics = self._active_metrics[execution_id]
        record = self._get_or_create_active_record(execution_id)
        metrics.job_count += 1

        if skipped:
            record.jobs_skipped += 1
        elif success:
            record.jobs_passed += 1
        else:
            metrics.error_count += 1
            record.jobs_failed += 1
            msg = (
                f"Job '{job_name}' failed: {error_message}"
                if error_message
                else f"Job '{job_name}' failed"
            )
            record.errors.append(msg)

        logger.debug(
            "Recorded job completion: %s (success: %s, skipped: %s)",
            job_name,
            success,
            skipped,
        )

    def record_warning(self, execution_id: str, warning: str) -> None:
        """Record a warning message for an active pipeline execution.

        Args:
            execution_id: Execution ID from start_monitoring
            warning: Warning text to record
        """
        if execution_id not in self._active_metrics:
            logger.warning("No active metrics found for execution ID %s", execution_id)
            return

        metrics = self._active_metrics[execution_id]
        record = self._get_or_create_active_record(execution_id)
        metrics.warning_count += 1
        record.warnings.append(warning)

    def finish_monitoring(
        self,
        execution_id: str,
        status: str = "completed",
        artifacts: list[str] | None = None,
        warnings: list[str] | None = None,
    ) -> PipelineMetrics:
        """Finish monitoring a pipeline execution and persist its metrics record.

        Args:
            execution_id: Execution ID from start_monitoring
            status: Final status of the pipeline
            artifacts: Optional artifact names/paths created during the execution
            warnings: Optional warning messages to attach to the execution

        Returns:
            Final pipeline metrics
        """
        if execution_id not in self._active_metrics:
            raise CodomyrmexError(
                f"No active metrics found for execution ID {execution_id}"
            )

        metrics = self._active_metrics[execution_id]
        record = self._get_or_create_active_record(execution_id)
        metrics.end_time = datetime.now()
        record.status = status

        if artifacts:
            record.artifacts_created.extend(artifacts)
        if warnings:
            record.warnings.extend(warnings)
            metrics.warning_count += len(warnings)

        if metrics.end_time and metrics.start_time:
            metrics.total_duration = max(
                0.0,
                (
                    _normalize_dt(metrics.end_time) - _normalize_dt(metrics.start_time)
                ).total_seconds(),
            )

        total_jobs = metrics.job_count
        if total_jobs > 0:
            raw_rate = ((total_jobs - metrics.error_count) / total_jobs) * 100.0
            metrics.success_rate = max(0.0, min(100.0, raw_rate))
        elif metrics.stage_count > 0:
            raw_rate = (
                (metrics.stage_count - metrics.error_count) / metrics.stage_count
            ) * 100.0
            metrics.success_rate = max(0.0, min(100.0, raw_rate))
        else:
            metrics.success_rate = (
                100.0
                if (status.lower() in _SUCCESS_STATUSES and metrics.error_count == 0)
                else 0.0
            )

        metrics_file = self.metrics_dir / f"metrics_{execution_id}.json"
        _atomic_write_json(metrics_file, record.to_dict())
        self._completed_executions[execution_id] = record

        logger.info(
            "Finished monitoring pipeline %s - Status: %s",
            metrics.pipeline_name,
            status,
        )

        # Clean up active metrics
        del self._active_metrics[execution_id]
        self._active_details.pop(execution_id, None)

        return metrics

    def _build_derived_metrics(
        self,
        record: _ExecutionRecord,
        report_type: ReportType,
        duration: float | None,
    ) -> dict[str, Any]:
        """Compute real report-type-specific derived metrics from recorded data."""
        metrics = record.metrics
        success_rate = metrics.success_rate
        if record.status == "running" and metrics.job_count > 0:
            raw_rate = (
                (metrics.job_count - metrics.error_count) / metrics.job_count
            ) * 100.0
            success_rate = max(0.0, min(100.0, raw_rate))

        derived: dict[str, Any] = {
            "report_type": report_type.value,
            "success_rate": round(success_rate, 2),
            "error_count": metrics.error_count,
            "warning_count": metrics.warning_count,
            "stage_count": metrics.stage_count,
            "job_count": metrics.job_count,
        }

        if report_type == ReportType.EXECUTION:
            derived.update(
                {
                    "stages_passed": record.stages_passed,
                    "stages_failed": record.stages_failed,
                    "jobs_passed": record.jobs_passed,
                    "jobs_failed": record.jobs_failed,
                    "jobs_skipped": record.jobs_skipped,
                    "artifact_count": len(record.artifacts_created),
                }
            )
        elif report_type == ReportType.PERFORMANCE:
            derived.update(
                {
                    "total_duration": duration if duration is not None else 0.0,
                    "avg_job_duration": (
                        round(duration / metrics.job_count, 4)
                        if (duration is not None and metrics.job_count > 0)
                        else None
                    ),
                    "avg_stage_duration": (
                        round(duration / metrics.stage_count, 4)
                        if (duration is not None and metrics.stage_count > 0)
                        else None
                    ),
                }
            )
        elif report_type == ReportType.QUALITY:
            derived.update(
                {
                    "job_pass_rate": (
                        round((record.jobs_passed / metrics.job_count) * 100.0, 2)
                        if metrics.job_count > 0
                        else 0.0
                    ),
                    "stage_pass_rate": (
                        round((record.stages_passed / metrics.stage_count) * 100.0, 2)
                        if metrics.stage_count > 0
                        else 0.0
                    ),
                    "failure_count": record.jobs_failed + record.stages_failed,
                    "skipped_jobs": record.jobs_skipped,
                }
            )
        elif report_type == ReportType.COMPLIANCE:
            derived.update(
                {
                    "has_errors": bool(record.errors or metrics.error_count > 0),
                    "has_warnings": bool(record.warnings or metrics.warning_count > 0),
                    "artifacts_recorded": len(record.artifacts_created),
                    "completed": metrics.end_time is not None,
                }
            )
        elif report_type == ReportType.SUMMARY:
            derived.update(
                {
                    "stages_passed": record.stages_passed,
                    "stages_failed": record.stages_failed,
                    "jobs_passed": record.jobs_passed,
                    "jobs_failed": record.jobs_failed,
                    "jobs_skipped": record.jobs_skipped,
                    "total_duration": duration if duration is not None else 0.0,
                    "avg_job_duration": (
                        round(duration / metrics.job_count, 4)
                        if (duration is not None and metrics.job_count > 0)
                        else None
                    ),
                    "artifact_count": len(record.artifacts_created),
                }
            )

        return derived

    def generate_report(
        self, execution_id: str, report_type: ReportType = ReportType.EXECUTION
    ) -> PipelineReport:
        """Generate a comprehensive pipeline report from recorded execution metrics.

        Args:
            execution_id: Execution ID to generate report for
            report_type: Type of report to generate

        Returns:
            Generated pipeline report

        Raises:
            CodomyrmexError: If no active or persisted metrics exist for ``execution_id``
        """
        record = self._get_execution_record(execution_id)
        if record is None:
            raise CodomyrmexError(
                f"No execution metrics found for execution ID {execution_id}"
            )

        metrics = record.metrics
        duration = metrics.total_duration if metrics.end_time is not None else None
        derived_metrics = self._build_derived_metrics(record, report_type, duration)

        report = PipelineReport(
            pipeline_name=metrics.pipeline_name,
            execution_id=record.execution_id,
            status=record.status,
            start_time=metrics.start_time,
            end_time=metrics.end_time,
            duration=duration,
            stages_executed=metrics.stage_count,
            jobs_executed=metrics.job_count,
            jobs_passed=record.jobs_passed,
            jobs_failed=record.jobs_failed,
            jobs_skipped=record.jobs_skipped,
            artifacts_created=list(record.artifacts_created),
            metrics=derived_metrics,
            errors=list(record.errors),
            warnings=list(record.warnings),
        )

        report_file = self.reports_dir / f"report_{execution_id}.json"
        _atomic_write_json(
            report_file,
            {
                "report_type": report_type.value,
                "pipeline_name": report.pipeline_name,
                "execution_id": report.execution_id,
                "status": report.status,
                "start_time": report.start_time.isoformat(),
                "end_time": report.end_time.isoformat() if report.end_time else None,
                "duration": report.duration,
                "stages_executed": report.stages_executed,
                "jobs_executed": report.jobs_executed,
                "jobs_passed": report.jobs_passed,
                "jobs_failed": report.jobs_failed,
                "jobs_skipped": report.jobs_skipped,
                "artifacts_created": report.artifacts_created,
                "metrics": report.metrics,
                "errors": report.errors,
                "warnings": report.warnings,
            },
        )
        self._reports[execution_id] = report

        logger.info(
            "Generated %s report for execution %s", report_type.value, execution_id
        )
        return report

    def get_pipeline_health(self, pipeline_name: str) -> dict[str, Any]:
        """Get real health status of a pipeline from active and persisted executions.

        Args:
            pipeline_name: Name of the pipeline to check

        Returns:
            Health status information derived from recorded executions
        """
        active_matching = [
            self._get_or_create_active_record(exec_id)
            for exec_id, metrics in self._active_metrics.items()
            if metrics.pipeline_name == pipeline_name
        ]
        completed_matching = [
            record
            for record in self._get_all_completed_records()
            if record.metrics.pipeline_name == pipeline_name
        ]

        if not active_matching and not completed_matching:
            return {
                "pipeline_name": pipeline_name,
                "status": "unknown",
                "last_execution": None,
                "success_rate": 0.0,
                "average_duration": 0.0,
                "active_executions": 0,
                "recent_failures": [],
            }

        if not completed_matching:
            latest_start = max(
                active_matching,
                key=lambda rec: _normalize_dt(rec.metrics.start_time),
            ).metrics.start_time
            return {
                "pipeline_name": pipeline_name,
                "status": "running",
                "last_execution": latest_start.isoformat(),
                "success_rate": 0.0,
                "average_duration": 0.0,
                "active_executions": len(active_matching),
                "recent_failures": [],
            }

        completed_matching.sort(
            key=lambda rec: (
                _normalize_dt(rec.metrics.end_time or rec.metrics.start_time),
                _normalize_dt(rec.metrics.start_time),
                rec.execution_id,
            )
        )
        latest = completed_matching[-1]
        last_dt = latest.metrics.end_time or latest.metrics.start_time
        if active_matching:
            latest_active = max(
                active_matching,
                key=lambda rec: _normalize_dt(rec.metrics.start_time),
            ).metrics.start_time
            if _normalize_dt(latest_active) > _normalize_dt(last_dt):
                last_dt = latest_active

        avg_success_rate = round(
            sum(rec.metrics.success_rate for rec in completed_matching)
            / len(completed_matching),
            2,
        )
        avg_duration = round(
            sum(rec.metrics.total_duration for rec in completed_matching)
            / len(completed_matching),
            4,
        )

        failed_records = [
            rec for rec in completed_matching if not self._is_successful_execution(rec)
        ]
        recent_failures = [
            {
                "execution_id": rec.execution_id,
                "status": rec.status,
                "timestamp": (
                    rec.metrics.end_time or rec.metrics.start_time
                ).isoformat(),
                "error_count": rec.metrics.error_count,
                "errors": list(rec.errors),
            }
            for rec in reversed(failed_records[-5:])
        ]

        latest_succeeded = self._is_successful_execution(latest)
        if avg_success_rate < 50.0 or (
            not latest_succeeded and latest.metrics.success_rate == 0.0
        ):
            status = "unhealthy"
        elif latest_succeeded and avg_success_rate >= 80.0:
            status = "healthy"
        else:
            status = "degraded"

        return {
            "pipeline_name": pipeline_name,
            "status": status,
            "last_execution": last_dt.isoformat(),
            "success_rate": avg_success_rate,
            "average_duration": avg_duration,
            "active_executions": len(active_matching),
            "recent_failures": recent_failures,
        }

    def get_metrics_summary(self, days: int = 7) -> dict[str, Any]:
        """Get summary of persisted pipeline metrics over the requested window.

        Args:
            days: Number of days to look back

        Returns:
            Metrics summary aggregated from completed executions in the window
        """
        cutoff = datetime.now() - timedelta(days=days)
        window = [
            rec
            for rec in self._get_all_completed_records()
            if _normalize_dt(rec.metrics.end_time or rec.metrics.start_time) >= cutoff
        ]
        window.sort(
            key=lambda rec: (
                _normalize_dt(rec.metrics.end_time or rec.metrics.start_time),
                _normalize_dt(rec.metrics.start_time),
                rec.execution_id,
            )
        )

        total_executions = len(window)
        if total_executions == 0:
            return {
                "period_days": days,
                "total_executions": 0,
                "successful_executions": 0,
                "failed_executions": 0,
                "average_success_rate": 0.0,
                "average_duration": 0.0,
                "most_active_pipeline": None,
                "trending_metrics": {
                    "performance": "insufficient_data",
                    "reliability": "insufficient_data",
                },
            }

        successful_executions = sum(
            1 for rec in window if self._is_successful_execution(rec)
        )
        failed_executions = total_executions - successful_executions
        average_success_rate = round(
            sum(rec.metrics.success_rate for rec in window) / total_executions,
            2,
        )
        average_duration = round(
            sum(rec.metrics.total_duration for rec in window) / total_executions,
            4,
        )

        pipeline_counts = Counter(rec.metrics.pipeline_name for rec in window)
        most_active_pipeline = min(
            pipeline_counts.items(),
            key=lambda item: (-item[1], item[0]),
        )[0]

        if total_executions < 2:
            trending_metrics = {
                "performance": "insufficient_data",
                "reliability": "insufficient_data",
            }
        else:
            midpoint = total_executions // 2
            earlier = window[:midpoint]
            later = window[midpoint:]

            earlier_dur = sum(r.metrics.total_duration for r in earlier) / len(earlier)
            later_dur = sum(r.metrics.total_duration for r in later) / len(later)
            dur_diff = later_dur - earlier_dur
            dur_threshold = max(abs(earlier_dur) * 0.05, 0.01)
            if dur_diff < -dur_threshold:
                performance_trend = "improving"
            elif dur_diff > dur_threshold:
                performance_trend = "degrading"
            else:
                performance_trend = "stable"

            earlier_rate = sum(r.metrics.success_rate for r in earlier) / len(earlier)
            later_rate = sum(r.metrics.success_rate for r in later) / len(later)
            rate_diff = later_rate - earlier_rate
            if rate_diff > 1.0:
                reliability_trend = "improving"
            elif rate_diff < -1.0:
                reliability_trend = "degrading"
            else:
                reliability_trend = "stable"

            trending_metrics = {
                "performance": performance_trend,
                "reliability": reliability_trend,
            }

        return {
            "period_days": days,
            "total_executions": total_executions,
            "successful_executions": successful_executions,
            "failed_executions": failed_executions,
            "average_success_rate": average_success_rate,
            "average_duration": average_duration,
            "most_active_pipeline": most_active_pipeline,
            "trending_metrics": trending_metrics,
        }


def monitor_pipeline_health(
    pipeline_name: str, workspace_dir: str | None = None
) -> dict[str, Any]:
    """Monitor pipeline health and return status.

    Args:
        pipeline_name: Name of the pipeline to monitor
        workspace_dir: Workspace directory for reports

    Returns:
        Pipeline health information
    """
    monitor = PipelineMonitor(workspace_dir)
    return monitor.get_pipeline_health(pipeline_name)


def generate_pipeline_reports(
    execution_id: str, report_types: list[ReportType], workspace_dir: str | None = None
) -> dict[str, PipelineReport]:
    """Generate multiple types of pipeline reports.

    Args:
        execution_id: Execution ID to generate reports for
        report_types: Types of reports to generate
        workspace_dir: Workspace directory for reports

    Returns:
        Dictionary of generated reports by type
    """
    monitor = PipelineMonitor(workspace_dir)
    reports = {}

    for report_type in report_types:
        reports[report_type.value] = monitor.generate_report(execution_id, report_type)

    return reports
