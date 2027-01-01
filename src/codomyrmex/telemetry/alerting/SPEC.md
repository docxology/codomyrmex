# Technical Specification - Alerting

**Version**: v1.0.0 | **Status**: Active | **Last Updated**: February 2026

**Module**: `codomyrmex.telemetry.alerting`
**Last Updated**: 2026-01-29

## 1. Purpose

Alert rule configuration and notification routing

## 2. Architecture

### 2.1 Components

```text
alerting/
├── __init__.py          # Module exports
├── README.md            # Documentation
├── AGENTS.md            # Agent guidelines
├── SPEC.md              # This file
├── PAI.md               # Personal AI context
├── alert_evaluator.py   # Metric snapshots
└── alerts.py            # Metric mappings
```

### 2.2 Dependencies

- Python 3.10+
- Parent module: `telemetry`

## 3. Interfaces

### 3.1 Public API

Import `Alert`, `AlertEngine`, `AlertEvaluator`, `AlertRule`, `AlertSeverity`
and `AlertState` from `codomyrmex.telemetry.alerting`. Rules accept
`metric_name`, `threshold` and `operator` for snapshots or `metric`, `condition`
and `message_template` for mappings. Both positional orders remain supported.

## 4. Implementation Notes

### 4.1 Rule and record compatibility

Both engines share rules, severity and state. The package's `Alert` is the
record exported by `alerts`. Calls such as `Alert(rule_name="busy", value=2.0)`
and the original positional mapping constructor remain valid. The snapshot
module's `alert_evaluator.Alert` subclass retains its positional order with
metric name, current value and threshold after the rule name.

Returned alerts, handler arguments and history entries are all instances of
the package's `Alert`. They expose `metric_name`, `threshold`, `value` (also
`current_value`) and `fired_at` (also `timestamp`). The `to_dict()` keys remain
`rule`, `severity`, `message`, `value` and `state`. When a snapshot rule clears,
its active record becomes resolved and that change is visible in history.

### 4.2 Limitations

- No persistence of alert history across sessions.
- Notification delivery (email, Slack) requires integration with external services via environment variables.

## 5. Testing

```bash
# Run tests for this module
uv run pytest tests/unit/telemetry/test_alerting_exports.py tests/unit/telemetry/test_alerts.py tests/unit/telemetry/test_observability_pipeline.py::TestAlertEvaluator
```

## 6. Future Considerations

- Define alert rule configuration classes (threshold, anomaly, composite rules)
- Implement notification routing to configurable channels (webhook, email, Slack)

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../../../README.md)
