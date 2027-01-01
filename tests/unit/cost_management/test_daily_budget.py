"""Thresholds and UTC day boundaries for the daily spend manager."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from codomyrmex.cost_management.budget_manager import BudgetManager


def test_warning_and_pause_emit_once_per_period():
    budget = BudgetManager(
        daily_limit=100.0, clock=datetime(2025, 1, 1, tzinfo=UTC).timestamp
    )
    for amount in (80.0, 1.0, 2.0, 7.0, 2.0):
        budget.record_spend("model", amount)
    assert [item.level for item in budget.get_alerts()] == ["warning", "paused"]
    assert budget.get_summary()["alert_count"] == 2
    budget.reset_daily()
    assert budget.can_spend()
    budget.record_spend("model", 85.0)
    assert [item.level for item in budget.get_alerts()] == [
        "warning",
        "paused",
        "warning",
    ]


def test_midnight_resumes_spending_and_rearms_thresholds():
    now = datetime(2025, 2, 28, 23, 59, 59, tzinfo=UTC)

    def clock():
        return now.timestamp()

    budget = BudgetManager(daily_limit=100.0, clock=clock)
    budget.record_spend("first", 80.0)
    budget.record_spend("first", 12.0)
    assert budget.is_paused
    assert not budget.can_spend()
    now += timedelta(seconds=1)
    assert budget.can_spend(1.0)
    assert not budget.is_paused
    assert budget.get_daily_spend() == 0
    assert budget.get_spend_by_model() == {}
    budget.record_spend("second", 81.0)
    assert budget.get_summary()["paused"] is False
    assert [item.level for item in budget.get_alerts()] == [
        "warning",
        "paused",
        "warning",
    ]
    assert budget.get_alerts()[-1].timestamp == now.timestamp()


def test_new_day_can_start_with_a_direct_pause():
    now = datetime(2025, 1, 1, tzinfo=UTC)

    def clock():
        return now.timestamp()

    budget = BudgetManager(clock=clock)
    for _ in range(2):
        budget.record_spend("model", 95.0)
        budget.record_spend("model", 1.0)
        assert budget.is_paused
        now += timedelta(days=1)
    assert not budget.is_paused
    assert [item.level for item in budget.get_alerts()] == ["paused", "paused"]


def test_concurrent_spends_and_summary_first_after_midnight():
    now = datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC)

    def clock():
        return now.timestamp()

    budget = BudgetManager(daily_limit=100.0, clock=clock)
    budget.record_spend("model", 79.0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        spends = [pool.submit(budget.record_spend, "model", 1.0) for _ in range(12)]
        for spend in spends:
            spend.result(timeout=3)
    assert [alert.level for alert in budget.get_alerts()] == ["warning", "paused"]
    assert budget.is_paused

    now += timedelta(seconds=1)
    summary = budget.get_summary()
    assert not summary["paused"]
    assert summary["daily_spend"] == 0
    assert summary["spend_by_model"] == {}
    assert summary["alert_count"] == 2
    budget.record_spend("model", 81.0)
    assert [alert.level for alert in budget.get_alerts()] == [
        "warning",
        "paused",
        "warning",
    ]
