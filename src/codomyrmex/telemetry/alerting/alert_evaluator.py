"""Alert evaluation engine.

Rule-based alerting: metric threshold → alert with severity
and configurable routing (log, webhook, event bus).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .alerts import _OPERATORS, AlertRule, AlertSeverity, AlertState
from .alerts import Alert as MappingAlert

if TYPE_CHECKING:
    from codomyrmex.telemetry.metric_aggregator import MetricAggregator


class Alert(MappingAlert):
    """A shared alert with the original snapshot constructor."""

    def __init__(
        self,
        rule_name: str,
        metric_name: str,
        current_value: float,
        threshold: float,
        severity: AlertSeverity = AlertSeverity.WARNING,
        state: AlertState = AlertState.FIRING,
        message: str = "",
        timestamp: float | None = None,
    ) -> None:
        super().__init__(
            rule_name=rule_name,
            severity=severity,
            message=message,
            value=current_value,
            state=state,
            metric_name=metric_name,
            threshold=threshold,
        )
        if timestamp is not None:
            self.timestamp = timestamp


class AlertEvaluator:
    """Evaluate alert rules against current metrics.

    Example::

        evaluator = AlertEvaluator(metrics=aggregator)
        evaluator.add_rule(
            AlertRule(
                name="high_latency",
                metric_name="latency_ms",
                threshold=100,
                operator="gt",
                severity=AlertSeverity.CRITICAL,
            )
        )
        alerts = evaluator.evaluate()
    """

    def __init__(self, metrics: MetricAggregator) -> None:
        self._metrics = metrics
        self._rules: dict[str, AlertRule] = {}
        self._alerts: list[Alert] = []
        self._active: dict[str, Alert] = {}

    @property
    def rule_count(self) -> int:
        return len(self._rules)

    @property
    def active_alerts(self) -> list[Alert]:
        return list(self._active.values())

    def add_rule(self, rule: AlertRule) -> None:
        """Register an alert rule."""
        self._rules[rule.name] = rule

    def remove_rule(self, name: str) -> bool:
        """Remove an alert rule."""
        return self._rules.pop(name, None) is not None

    def evaluate(self) -> list[Alert]:
        """Evaluate all rules against current metrics.

        Returns:
            list of newly fired alerts.
        """
        new_alerts: list[Alert] = []
        snap = self._metrics.snapshot()

        for rule in self._rules.values():
            value = self._get_metric_value(rule, snap)
            if value is None:
                continue

            if rule.operator not in _OPERATORS:
                continue

            if rule.evaluate(value):
                alert = Alert(
                    rule_name=rule.name,
                    metric_name=rule.metric_name,
                    current_value=value,
                    threshold=rule.threshold,
                    severity=rule.severity,
                    message=rule.message
                    or f"{rule.name}: {value} {rule.operator} {rule.threshold}",
                )
                new_alerts.append(alert)
                self._active[rule.name] = alert
            # Resolve if previously active
            elif rule.name in self._active:
                self._active[rule.name].state = AlertState.RESOLVED
                del self._active[rule.name]

        self._alerts.extend(new_alerts)
        return new_alerts

    def alert_history(self) -> list[Alert]:
        """Get full alert history."""
        return list(self._alerts)

    def _get_metric_value(self, rule: AlertRule, snap: Any) -> float | None:
        """Extract metric value from snapshot."""
        if rule.metric_name in snap.counters:
            return snap.counters[rule.metric_name]
        if rule.metric_name in snap.gauges:
            return snap.gauges[rule.metric_name]
        hist = snap.histograms.get(rule.metric_name, {})
        if hist:
            return hist.get("mean")
        return None


__all__ = ["Alert", "AlertEvaluator", "AlertRule", "AlertSeverity", "AlertState"]
