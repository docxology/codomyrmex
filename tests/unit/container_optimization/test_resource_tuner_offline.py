"""Resource sizing works in the base install and with the optional SDK."""

import pytest


def test_resource_tuner_without_daemon(monkeypatch):
    monkeypatch.setenv("PATH", "")
    from codomyrmex.container_optimization import ResourceTuner
    from codomyrmex.container_optimization.resource_tuner import ResourceUsage

    usage = ResourceUsage("sample", 5.0, 32 * 1024**2, 64 * 1024**2, 50.0)
    with ResourceTuner() as tuner:
        assert tuner.suggest_limits(usage)["memory_limit"] == "64m"
        with pytest.raises(RuntimeError, match="Docker client not available"):
            tuner.analyze_usage("sample")
