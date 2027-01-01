"""Validate configuration without performing any fault action."""

import pytest

from codomyrmex.testing.chaos import FaultConfig, FaultInjector, FaultType


@pytest.mark.unit
@pytest.mark.parametrize(
    "kind", [FaultType.RESOURCE_EXHAUSTION, FaultType.NETWORK_PARTITION]
)
def test_unsupported_configuration_is_rejected_before_selection(kind):
    registry = FaultInjector()
    registry.register_fault("example", FaultConfig(kind, probability=1.0))
    with pytest.raises(NotImplementedError, match=kind.value):
        registry.should_inject("example")
    assert registry.remove_fault("example")
    assert not registry.should_inject("example")
