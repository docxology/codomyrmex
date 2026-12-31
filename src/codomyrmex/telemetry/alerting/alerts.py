"""Rule-based alert engine for telemetry data.

Evaluates alert rules against metric values and fires notifications.
"""

from __future__ import annotations

import operator as comparison
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


class AlertSeverity(Enum):
    """Alert severity levels."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertState(Enum):
    """Alert state."""

    OK = "ok"
    FIRING = "firing"
    RESOLVED = "resolved"


_OPERATORS = {
    "gt": comparison.gt,
    "lt": comparison.lt,
    "gte": comparison.ge,
    "lte": comparison.le,
    "eq": comparison.eq,
}


@dataclass(init=False)
class AlertRule:
    """An alerting rule.

    Attributes:
        name: Rule identifier.
        metric_name: Metric to evaluate.
        threshold: Threshold value.
        operator: Comparison operator (gt, lt, gte, lte, eq).
        severity: Alert severity.
        message: Alert message template.
    """

    name: str
    metric_name: str
    threshold: float
    operator: str = "gt"
    severity: AlertSeverity = AlertSeverity.WARNING
    message: str = ""

    def __init__(
        self,
        name: str,
        metric_name: str | None = None,
        condition: str | float | None = None,
        threshold: float | str | None = None,
        severity: AlertSeverity = AlertSeverity.WARNING,
        message: str = "",
        *,
        metric: str | None = None,
        operator: str | None = None,
        message_template: str | None = None,
    ) -> None:
        """Accept both (metric, condition, threshold) and (metric, threshold, operator)."""
        if metric_name is None:
            metric_name = metric
        elif metric is not None:
            raise TypeError("Specify either metric or metric_name")
        if metric_name is None:
            raise TypeError("A metric name is required")

        # A numeric third argument is the snapshot API's threshold.
        if condition is not None and not isinstance(condition, str):
            if threshold is not None and not isinstance(threshold, str):
                raise TypeError("Threshold specified twice")
            condition, threshold = threshold, condition
        if isinstance(threshold, str):
            raise TypeError("A numeric threshold is required")
        if operator is not None and condition is not None:
            raise TypeError("Specify either condition or operator")
        self.name = name
        self.metric_name = metric_name
        self.threshold = 0.0 if threshold is None else threshold
        self.operator = operator if operator is not None else condition or "gt"
        self.severity = severity
        self.message = message
        if message_template is not None:
            self.message_template = message_template

    @property
    def metric(self) -> str:
        return self.metric_name

    @metric.setter
    def metric(self, value: str) -> None:
        self.metric_name = value

    @property
    def condition(self) -> str:
        return self.operator

    @condition.setter
    def condition(self, value: str) -> None:
        self.operator = value

    @property
    def message_template(self) -> str:
        return self.message or "{metric} is {value} (threshold: {threshold})"

    @message_template.setter
    def message_template(self, value: str) -> None:
        self.message = value

    def evaluate(self, value: float) -> bool:
        """Compare a single metric value using the shared operator table."""
        op = _OPERATORS.get(self.operator)
        return op(value, self.threshold) if op is not None else False


@dataclass
class Alert:
    """A fired alert.

    Attributes:
        rule_name: Name of the rule that fired.
        severity: Alert severity.
        message: Human-readable message.
        value: Metric value that triggered.
        state: Current alert state.
        fired_at: Timestamp, also exposed as timestamp.
        metric_name: Metric that triggered the rule.
        threshold: Rule threshold.
    """

    rule_name: str
    severity: AlertSeverity = AlertSeverity.WARNING
    message: str = ""
    value: float = 0.0
    state: AlertState = AlertState.FIRING
    fired_at: float = 0.0
    metric_name: str = field(default="", kw_only=True)
    threshold: float = field(default=0.0, kw_only=True)

    def __post_init__(self) -> None:
        if not self.fired_at:
            self.fired_at = time.time()

    @property
    def current_value(self) -> float:
        """Snapshot spelling of the triggering value."""
        return self.value

    @current_value.setter
    def current_value(self, value: float) -> None:
        self.value = value

    @property
    def timestamp(self) -> float:
        """Snapshot spelling of the firing time."""
        return self.fired_at

    @timestamp.setter
    def timestamp(self, value: float) -> None:
        self.fired_at = value

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule_name,
            "severity": self.severity.value,
            "message": self.message,
            "value": self.value,
            "state": self.state.value,
        }


AlertHandler = Callable[[Alert], None]


class AlertEngine:
    """Evaluate metrics against rules and fire alerts.

    Usage::

        engine = AlertEngine()
        engine.add_rule(AlertRule("high_error_rate", "error_rate", "gt", 0.05))
        alerts = engine.evaluate({"error_rate": 0.08})
    """

    def __init__(self) -> None:
        self._rules: list[AlertRule] = []
        self._handlers: list[AlertHandler] = []
        self._alert_history: list[Alert] = []

    def add_rule(self, rule: AlertRule) -> None:
        self._rules.append(rule)

    def on_alert(self, handler: AlertHandler) -> None:
        self._handlers.append(handler)

    def evaluate(self, metrics: dict[str, float]) -> list[Alert]:
        """Evaluate all rules against provided metrics.

        Returns:
            list of fired alerts.
        """
        fired: list[Alert] = []
        for rule in self._rules:
            value = metrics.get(rule.metric)
            if value is not None and rule.evaluate(value):
                msg = rule.message_template.format(
                    metric=rule.metric,
                    value=value,
                    threshold=rule.threshold,
                )
                alert = Alert(
                    rule_name=rule.name,
                    severity=rule.severity,
                    message=msg,
                    value=value,
                    metric_name=rule.metric_name,
                    threshold=rule.threshold,
                )
                fired.append(alert)
                self._alert_history.append(alert)

                for handler in self._handlers:
                    try:
                        handler(alert)
                    except Exception as e:
                        logger.warning(
                            "Alert handler failed for rule %s: %s", rule.name, e
                        )

        return fired

    @property
    def rule_count(self) -> int:
        return len(self._rules)

    @property
    def history(self) -> list[Alert]:
        """History."""
        return list(self._alert_history)


__all__ = ["Alert", "AlertEngine", "AlertRule", "AlertSeverity", "AlertState"]
