"""Exercise HTTP response handling with the standard library and in-memory bodies."""

from email.message import Message
from functools import partial
from io import BytesIO
from urllib.request import HTTPDefaultErrorHandler, Request

import pytest

from codomyrmex.deployment.health_checks.checks import HTTPHealthCheck
from codomyrmex.deployment.health_checks.models import HealthStatus


@pytest.mark.parametrize(
    ("actual", "expected", "body", "status"),
    [
        (302, 302, None, HealthStatus.HEALTHY),
        (404, 404, "missing", HealthStatus.HEALTHY),
        (404, 404, "different", HealthStatus.UNHEALTHY),
        (503, 503, None, HealthStatus.HEALTHY),
        (503, 200, None, HealthStatus.UNHEALTHY),
    ],
)
def test_http_errors_are_closed_and_validated(actual, expected, body, status):
    url = "https://example.invalid/status"
    check = HTTPHealthCheck("status", url, expected_status=expected, expected_body=body)
    content = BytesIO(b"missing")
    # This is the urllib handler which raises HTTPError for a received response.
    open_response = partial(
        HTTPDefaultErrorHandler().http_error_default,
        Request(url),
        content,
        actual,
        "response",
        Message(),
    )
    result = check._check_response(open_response)
    assert result.status == status
    assert result.details["status_code"] == actual
    assert content.closed
