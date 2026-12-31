"""Deadline and retry contracts with real synchronization and actions."""

import threading
import time

import pytest

from codomyrmex.maintenance.health.health_check import (
    HealthCheck,
    HealthChecker,
    HealthStatus,
)
from codomyrmex.maintenance.health.scheduler import (
    MaintenanceScheduler,
    MaintenanceTask,
    ScheduleConfig,
    TaskStatus,
)


@pytest.mark.parametrize(
    ("critical", "overall"),
    [(False, HealthStatus.DEGRADED), (True, HealthStatus.UNHEALTHY)],
)
def test_probe_deadline_and_criticality(critical, overall):
    release = threading.Event()
    finished = threading.Event()

    def check():
        release.wait(3)
        finished.set()
        return HealthStatus.HEALTHY, "ready", {}

    checker = HealthChecker()
    checker.register(
        HealthCheck("slow", "Wait", check, critical=critical, timeout_ms=50)
    )
    try:
        report = checker.run_all()
        assert not finished.is_set()
        assert report.overall_status == overall
        assert report.unhealthy_count == 1
        assert report.checks[0].status == HealthStatus.UNHEALTHY
        assert "timed out" in report.checks[0].message
    finally:
        release.set()
        assert finished.wait(2)
    assert checker.last_result("slow") is report.checks[0]


def test_timeout_does_not_retry_over_a_running_action():
    release = threading.Event()
    finished = threading.Event()
    calls = []

    def action():
        calls.append(threading.current_thread())
        release.wait(3)
        finished.set()

    scheduler = MaintenanceScheduler()
    schedule = ScheduleConfig(
        max_retries=2, timeout_seconds=0.05, retry_delay_seconds=0
    )
    task = MaintenanceTask("slow", "Wait", action, schedule)
    scheduler.register(task)
    try:
        result = scheduler.execute("slow")
        assert result.status == TaskStatus.FAILED
        assert "timed out" in result.error
        assert result.retries_used == 0
        assert not finished.is_set()
        assert task.last_result is result
        assert scheduler.history() == [result]
        assert scheduler.execute("slow").status == TaskStatus.FAILED
    finally:
        release.set()
        assert finished.wait(2)
    assert len(calls) == 1
    calls[0].join(timeout=2)
    assert not calls[0].is_alive()
    schedule.timeout_seconds = 2  # Recovery no longer depends on a 50 ms deadline.
    assert scheduler.execute("slow").status == TaskStatus.COMPLETED
    assert len(calls) == 2


def test_exhausted_retries_preserve_the_final_error_and_attempt_count():
    attempts = []

    def fail():
        attempts.append(len(attempts) + 1)
        raise ValueError(f"attempt {attempts[-1]}")

    scheduler = MaintenanceScheduler()
    schedule = ScheduleConfig(max_retries=2, retry_delay_seconds=0)
    scheduler.register(MaintenanceTask("fail", "Fail repeatedly", fail, schedule))
    result = scheduler.execute("fail")
    assert attempts == [1, 2, 3]
    assert result.status == TaskStatus.FAILED
    assert result.retries_used == 2
    assert result.error == "attempt 3"
    assert scheduler.history() == [result]


def test_retry_honors_delay_and_distinguishes_an_action_timeout_error():
    starts = []

    def transient():
        starts.append(time.monotonic())
        if len(starts) == 1:
            raise TimeoutError("transient action error")
        return len(starts)

    scheduler = MaintenanceScheduler()
    schedule = ScheduleConfig(max_retries=1, retry_delay_seconds=0.03)
    scheduler.register(MaintenanceTask("retry", "Retry once", transient, schedule))
    result = scheduler.execute("retry")
    assert result.status == TaskStatus.COMPLETED
    assert result.output == 2
    assert starts[1] - starts[0] >= schedule.retry_delay_seconds
    assert result.retries_used == 1
