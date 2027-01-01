<!-- agents: curated -->

# Maintaining cloud fixtures

Follow the [test guidance](../AGENTS.md) and the
[zero-mock policy](../../docs/development/testing-strategy.md).
Keep these named implementations at the external service boundary. Exercise
the production client and check observable state, serialized data and errors.
Do not add generic attribute creation, call recording or configurable responses.

Create resources separately for each test. Keep network tests on an ephemeral
loopback port and disable environment proxies on the client session. Never
use provider credentials or start a live delivery.

Run `uv run --locked pytest -q tests/unit/cloud tests/unit/test_zero_mock_policy.py`.
See the [fixture inventory](README.md) and [behavioral specification](SPEC.md).
