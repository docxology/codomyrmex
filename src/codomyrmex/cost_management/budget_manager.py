"""Dynamic budget management subsystem.

Provides real-time budget enforcement with automatic pause at configurable
thresholds. Integrates with cost tracking to prevent overspend.

Example::

    budget = BudgetManager(daily_limit=10.0)
    budget.record_spend("gpt-4o", 0.05)
    assert budget.can_spend(0.01)  # True if under budget
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SpendRecord:
    """A single spend event.

    Attributes:
        model: Model or service name.
        amount: Amount spent (USD).
        timestamp: Unix timestamp.
        metadata: Additional context.
    """

    model: str
    amount: float
    timestamp: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BudgetAlert:
    """A budget threshold alert.

    Attributes:
        level: Alert level (``"warning"``, ``"critical"``, ``"paused"``).
        threshold: Utilization threshold that was breached.
        current_utilization: Current utilization ratio (0.0–1.0).
        message: Human-readable alert message.
        timestamp: When the alert was triggered.
    """

    level: str
    threshold: float
    current_utilization: float
    message: str
    timestamp: float = field(default_factory=time.time)


class BudgetManager:
    """Real-time budget enforcement with automatic pause.

    Args:
        daily_limit: Maximum daily spend in USD.
        warning_threshold: Utilization ratio for warning (default: 0.80).
        pause_threshold: Utilization ratio for auto-pause (default: 0.90).
        clock: Unix time source for spend, alert and UTC day boundaries.

    Example::

        mgr = BudgetManager(daily_limit=50.0)
        mgr.record_spend("gpt-4o", 2.50)
        if mgr.can_spend(1.00):
            # Proceed with API call
            mgr.record_spend("gpt-4o", 1.00)
    """

    def __init__(
        self,
        daily_limit: float = 100.0,
        warning_threshold: float = 0.80,
        pause_threshold: float = 0.90,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._daily_limit = daily_limit
        self._warning = warning_threshold
        self._pause = pause_threshold
        self._lock = threading.RLock()
        self._records: list[SpendRecord] = []
        self._alerts: list[BudgetAlert] = []
        self._clock = clock
        self._day = _start_of_day(clock())
        self._paused = False
        self._warned = False
        self._webhooks: list[str] = []

    def _refresh_day(self, timestamp: float) -> float:
        """Rearm daily limits under the lock. Retain historical alerts."""
        day = _start_of_day(timestamp)
        if self._day != day:
            self._day = day
            self._paused = False
            self._warned = False
        return day

    def _daily_spend(self, timestamp: float) -> float:
        day = self._refresh_day(timestamp)
        return sum(r.amount for r in self._records if r.timestamp >= day)

    def record_spend(
        self,
        model: str,
        amount: float,
        metadata: dict[str, Any] | None = None,
    ) -> SpendRecord:
        """Record a spend event and check thresholds.

        Args:
            model: Model or service that incurred the cost.
            amount: Amount in USD.
            metadata: Optional context.

        Returns:
            The recorded :class:`SpendRecord`.
        """
        with self._lock:
            record = SpendRecord(
                model=model,
                amount=amount,
                timestamp=self._clock(),
                metadata=metadata or {},
            )
            self._records.append(record)
            self._check_thresholds(record.timestamp)
        return record

    def can_spend(self, amount: float = 0.0) -> bool:
        """Check if spending is allowed.

        Args:
            amount: Proposed spend amount.

        Returns:
            ``True`` if daily spend + amount is under pause threshold.
        """
        with self._lock:
            current = self._daily_spend(self._clock())
            return not self._paused and (current + amount) <= (
                self._daily_limit * self._pause
            )

    def get_daily_spend(self) -> float:
        """Get total spend for today.

        Returns:
            Total spend in USD for the current day.
        """
        with self._lock:
            return self._daily_spend(self._clock())

    def get_utilization(self) -> float:
        """Get current budget utilization ratio.

        Returns:
            Ratio of daily spend to daily limit (0.0–1.0+).
        """
        if self._daily_limit <= 0:
            return 0.0
        return self.get_daily_spend() / self._daily_limit

    def _check_thresholds(self, timestamp: float) -> None:
        """Emit each threshold once per UTC day or explicit reset."""
        spend = self._daily_spend(timestamp)
        if self._paused:
            return
        util = spend / self._daily_limit if self._daily_limit > 0 else 0.0

        if util >= self._pause:
            self._paused = True
            alert = BudgetAlert(
                level="paused",
                threshold=self._pause,
                current_utilization=util,
                timestamp=timestamp,
                message=f"Budget paused: {util:.0%} of ${self._daily_limit:.2f} daily limit used",
            )
            self._alerts.append(alert)
            logger.warning(alert.message)
        elif util >= self._warning and not self._warned:
            self._warned = True
            alert = BudgetAlert(
                level="warning",
                threshold=self._warning,
                current_utilization=util,
                timestamp=timestamp,
                message=f"Budget warning: {util:.0%} of ${self._daily_limit:.2f} daily limit used",
            )
            self._alerts.append(alert)
            logger.warning(alert.message)

    def get_spend_by_model(self) -> dict[str, float]:
        """Get spend breakdown by model.

        Returns:
            dict mapping model names to total spend.
        """
        breakdown: dict[str, float] = defaultdict(float)
        with self._lock:
            today = self._refresh_day(self._clock())
            for r in self._records:
                if r.timestamp >= today:
                    breakdown[r.model] += r.amount
        return dict(breakdown)

    def get_alerts(self) -> list[BudgetAlert]:
        """Get all budget alerts."""
        with self._lock:
            return list(self._alerts)

    def get_summary(self) -> dict[str, Any]:
        """Return a budget summary.

        Returns:
            dict with ``daily_limit``, ``daily_spend``, ``utilization``, etc.
        """
        with self._lock:
            breakdown = self.get_spend_by_model()
            spend = sum(breakdown.values())
            utilization = spend / self._daily_limit if self._daily_limit > 0 else 0.0
            return {
                "daily_limit": self._daily_limit,
                "daily_spend": round(spend, 4),
                "utilization": round(utilization, 4),
                "paused": self._paused,
                "alert_count": len(self._alerts),
                "spend_by_model": breakdown,
            }

    def reset_daily(self) -> None:
        """Reset daily spend tracking."""
        with self._lock:
            today = self._refresh_day(self._clock())
            self._records = [r for r in self._records if r.timestamp < today]
            self._paused = False
            self._warned = False

    def register_webhook(self, url: str) -> None:
        """Register a webhook URL for budget alerts.

        Args:
            url: Webhook endpoint URL.
        """
        self._webhooks.append(url)

    @property
    def is_paused(self) -> bool:
        """Whether spending is currently paused."""
        with self._lock:
            self._refresh_day(self._clock())
            return self._paused


def _start_of_day(timestamp: float) -> float:
    """Get the start of the UTC day containing this Unix timestamp."""
    import datetime

    now = datetime.datetime.fromtimestamp(timestamp, tz=datetime.UTC)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.timestamp()


_singleton: BudgetManager | None = None


def get_budget_manager() -> BudgetManager:
    """Get the global budget manager singleton."""
    global _singleton
    if _singleton is None:
        _singleton = BudgetManager()
    return _singleton


__all__ = [
    "BudgetAlert",
    "BudgetManager",
    "SpendRecord",
    "get_budget_manager",
]
