"""Check classification of inert text and ordinary string formatting."""

import pytest

from codomyrmex.security.digital.security_analyzer import (
    SecurityAnalyzer,
    SecurityIssue,
)
from codomyrmex.security.scanning import SQLInjectionRule

pytestmark = pytest.mark.unit


def test_formatting_outside_query_arguments_is_ignored():
    rule = SQLInjectionRule()
    text = (
        'logger.info("hello {}".format(name))\n'
        'label = "item-{}".format(number)\n'
        'cursor.execute("SELECT 1"); print("{}".format(value))\n'
        'cursor.execute("SELECT {}".format(number))'
    )
    assert [hit.line_number for hit in rule.check(text, "example.txt")] == [4]


@pytest.mark.parametrize(
    ("fragment", "expected", "severity"),
    [
        ("query +", SecurityIssue.SQL_INJECTION, "HIGH"),
        (".innerHTML =", SecurityIssue.XSS_VULNERABILITY, "HIGH"),
        ("subprocess.run(example, shell=True", SecurityIssue.COMMAND_INJECTION, "HIGH"),
        ("eval(", SecurityIssue.COMMAND_INJECTION, "CRITICAL"),
        ("exec(", SecurityIssue.COMMAND_INJECTION, "CRITICAL"),
        ("os.path.join(input", SecurityIssue.PATH_TRAVERSAL, "HIGH"),
        (
            'password = "example-only"',  # pragma: allowlist secret
            SecurityIssue.HARD_CODED_SECRET,
            "HIGH",
        ),
        ("hashlib.md5(", SecurityIssue.WEAK_CRYPTO, "MEDIUM"),
        ("random.choice", SecurityIssue.INSECURE_RANDOM, "LOW"),
    ],
)
def test_existing_pattern_classification(fragment, expected, severity):
    (finding,) = SecurityAnalyzer()._analyze_patterns(fragment, "example.txt")
    assert (finding.issue_type, finding.severity) == (expected, severity)
