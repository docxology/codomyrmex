"""Package identity, calendar boundaries and release history contracts."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tomllib
from datetime import date
from importlib.metadata import version

import pytest
from packaging.version import Version
from scripts.release.calver import (
    check_project,
    check_release,
    next_from_tags,
    next_version,
    parse_version,
)
from tests.support.repo_paths import REPO_ROOT

from codomyrmex import get_version
from codomyrmex.release import PackageMetadata, ReleaseValidator
from codomyrmex.release.__main__ import _project_metadata
from codomyrmex.release.mcp_tools import release_validate

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "invalid",
    [
        "0000.1.0",
        "999.1.0",
        "2026.0.0",
        "2026.13.0",
        "2026.09.0",
        "2026.9.00",
        "2026.9.-1",
        "2026.9.1rc1",
        "2026.9.1\n",
        "v2026.9.1",
        "2026.9",
        "1.3.1",
    ],
)
def test_reject_noncanonical_release(invalid):
    with pytest.raises(ValueError):
        parse_version(invalid)


@pytest.mark.parametrize(
    ("previous", "today", "expected"),
    [
        ("1.3.1", date(2026, 12, 1), "2026.12.0"),
        ("2026.9.0", date(2026, 9, 30), "2026.9.1"),
        ("2026.9.9", date(2026, 9, 30), "2026.9.10"),
        ("2026.9.10", date(2026, 10, 1), "2026.10.0"),
        ("2026.12.4", date(2027, 1, 1), "2027.1.0"),
    ],
)
def test_calendar_transition(previous, today, expected):
    result = next_version(previous, today)
    assert result == expected
    assert str(Version(result)) == result
    assert Version(result) > Version(previous)


def test_history_is_numeric_and_excludes_only_the_candidate_and_nonpackage_tags():
    tags = ["v1.3.1", "v1.3.0-paper", *(f"v2026.9.{n}" for n in reversed(range(12)))]
    today = date(2026, 9, 30)
    check_release("2026.9.11", "2026.9.11", tags, today)
    with pytest.raises(ValueError, match="Incomplete release history"):
        check_release("2026.9.9", "2026.9.9", tags, today)
    with pytest.raises(ValueError, match="Expected next"):
        check_release("2026.9.13", "2026.9.13", tags, today)
    with pytest.raises(ValueError, match="precedes"):
        check_release("2026.9.11", "2026.9.11", tags, date(2026, 8, 31))
    with pytest.raises(ValueError, match="must equal"):
        check_release("2026.9.11", "2026.9.12", tags, today)
    with pytest.raises(ValueError, match="fetch all tags"):
        check_release("2026.9.11", "2026.9.11", [], today)


def test_proposal_uses_released_tags_not_the_candidate():
    today = date(2026, 12, 15)
    tags = ["v1.3.0-paper", "v1.3.1"]
    candidate = next_from_tags(tags, today)
    assert candidate == "2026.12.0"
    check_release(candidate, candidate, tags, today)
    assert next_from_tags([*tags, f"v{candidate}"], today) == "2026.12.1"
    with pytest.raises(ValueError, match="Incomplete release history"):
        next_from_tags([*tags, "v2026.12.1"], today)
    with pytest.raises(ValueError, match="YYYY.M.N"):
        next_from_tags([*tags, "v2026.012.0"], today)


def test_changelog_must_include_notes_for_the_candidate(tmp_path):
    for name in (
        "pyproject.toml",
        "package.json",
        "skill.json",
        "AGENTS.md",
        "SPEC.md",
        "docs/README.md",
    ):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(REPO_ROOT / name, tmp_path / name)
    (tmp_path / "CHANGELOG.md").write_text(
        f"## [{get_version()}] - In development\n\n## [1.3.1]\nLegacy notes\n"
    )
    with pytest.raises(ValueError, match="nonempty"):
        check_project(tmp_path)


def test_checkout_distribution_cli_and_release_defaults_agree(tmp_path):
    expected = check_project(REPO_ROOT)
    with (REPO_ROOT / "uv.lock").open("rb") as stream:
        packages = tomllib.load(stream)["package"]
    assert [p["version"] for p in packages if p["name"] == "codomyrmex"] == [expected]
    assert version("codomyrmex") == get_version() == expected
    assert PackageMetadata().version == ReleaseValidator().certify().version == expected
    assert release_validate()["version"] == expected
    result = subprocess.run(
        [sys.executable, "-m", "codomyrmex.cli", "--version"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        text=True,
        timeout=30,
    )
    assert result.stdout == f"{expected}\n"


def test_report_edition_does_not_follow_software_releases():
    report = _project_metadata(REPO_ROOT)
    assert report.version == "1.3.0"
    assert report.doi == "10.5281/zenodo.21750800"
