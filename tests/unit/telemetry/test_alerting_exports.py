"""Exercise both alert engines with rules from the public package."""

import pytest

from codomyrmex.telemetry.alerting import (
    Alert,
    AlertEngine,
    AlertEvaluator,
    AlertRule,
    AlertSeverity,
    AlertState,
    alerts,
)
from codomyrmex.telemetry.alerting.alert_evaluator import Alert as SnapshotAlert
from codomyrmex.telemetry.metric_aggregator import MetricAggregator


def test_package_rule_fires_and_resolves_on_a_real_metric():
    metrics = MetricAggregator()
    metrics.gauge("latency", 120.0)
    evaluator = AlertEvaluator(metrics)
    evaluator.add_rule(
        AlertRule(
            name="slow",
            metric_name="latency",
            threshold=100.0,
            operator="gt",
            severity=AlertSeverity.CRITICAL,
        )
    )
    [alert] = evaluator.evaluate()
    assert isinstance(alert, Alert)
    assert alert.state is AlertState.FIRING
    assert alert.severity is AlertSeverity.CRITICAL
    assert isinstance(alert, SnapshotAlert)
    assert alert.metric_name == "latency" and alert.threshold == 100.0
    assert alert.current_value == alert.value == 120.0
    assert alert.timestamp == alert.fired_at > 0
    assert evaluator.active_alerts[0] is alert
    assert evaluator.alert_history()[0] is alert
    metrics.gauge("latency", 70.0)
    assert evaluator.evaluate() == []
    assert alert.state is AlertState.RESOLVED
    assert evaluator.active_alerts == []
    assert evaluator.alert_history()[0].to_dict()["state"] == "resolved"


def test_package_alert_retains_mapping_constructor_and_serialization():
    assert Alert is alerts.Alert
    minimal = Alert(rule_name="busy")
    assert minimal.value == 0.0 and minimal.fired_at > 0
    record = Alert(rule_name="busy", value=2.0, fired_at=123.0)
    assert record.to_dict() == {
        "rule": "busy",
        "severity": "warning",
        "message": "",
        "value": 2.0,
        "state": "firing",
    }
    assert record.timestamp == record.fired_at == 123.0
    positional = Alert("busy", AlertSeverity.WARNING, "", 2.0, AlertState.FIRING, 123.0)
    assert positional == record


def test_snapshot_constructor_retains_positional_order_and_live_aliases():
    record = SnapshotAlert(
        "busy", "jobs", 2.0, 1.0, AlertSeverity.INFO, AlertState.FIRING, "busy", 0.0
    )
    assert isinstance(record, Alert)
    assert record.timestamp == record.fired_at == 0.0
    assert record.metric_name == "jobs" and record.threshold == 1.0
    record.current_value = 3.0
    assert record.to_dict()["value"] == 3.0
    record.fired_at = 456.0
    assert record.timestamp == 456.0


def test_mapping_engine_returns_package_alerts_to_handlers_and_history():
    engine = AlertEngine()
    received = []
    engine.on_alert(received.append)
    engine.add_rule(
        alerts.AlertRule("slow", metric="latency", condition="gt", threshold=100.0)
    )
    [alert] = engine.evaluate({"latency": 120.0})
    assert isinstance(alert, alerts.Alert)
    assert isinstance(alert, Alert)
    assert received == [alert] and received[0] is alert
    assert engine.history == [alert] and engine.history[0] is alert
    assert alert.metric_name == "latency" and alert.threshold == 100.0
    assert alert.timestamp == alert.fired_at > 0
    assert alert.current_value == alert.value == 120.0
    assert alert.to_dict() == {
        "rule": "slow",
        "severity": "warning",
        "message": "latency is 120.0 (threshold: 100.0)",
        "value": 120.0,
        "state": "firing",
    }


@pytest.mark.parametrize(
    "rule",
    [
        AlertRule("slow", metric="latency", condition="gte", threshold=100.0),
        AlertRule("slow", "latency", "gte", 100.0),
        AlertRule("slow", metric_name="latency", operator="gte", threshold=100.0),
        AlertRule("slow", "latency", 100.0, "gte"),
    ],
)
def test_package_rule_works_with_both_engines(rule):
    metrics = MetricAggregator()
    metrics.gauge("latency", 100.0)
    evaluator = AlertEvaluator(metrics)
    engine = AlertEngine()
    evaluator.add_rule(rule)
    engine.add_rule(rule)
    [snapshot] = evaluator.evaluate()
    [mapping] = engine.evaluate({"latency": 100.0})
    assert isinstance(snapshot, Alert) and isinstance(mapping, Alert)
    assert snapshot.state is mapping.state is AlertState.FIRING
    assert snapshot.severity is mapping.severity is AlertSeverity.WARNING
    assert snapshot.current_value == mapping.value == 100.0
    assert rule.metric == rule.metric_name == "latency"
    assert rule.operator == rule.condition == "gte"
    assert engine.evaluate({"latency": 99.0}) == []


def test_package_retains_legacy_message_template_and_defaults():
    engine = AlertEngine()
    rule = AlertRule(
        "busy",
        metric="jobs",
        message_template="{metric}={value}",
        severity=AlertSeverity.CRITICAL,
    )
    assert rule.evaluate(1.0)
    engine.add_rule(rule)
    [alert] = engine.evaluate({"jobs": 1.0})
    assert alert.message == "jobs=1.0"
    assert alert.severity is AlertSeverity.CRITICAL
