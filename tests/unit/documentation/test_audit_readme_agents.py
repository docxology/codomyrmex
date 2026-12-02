"""Tests for the package-wide README/AGENTS audit."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
AUDITOR_PATH = REPO_ROOT / "scripts" / "documentation" / "audit_readme_agents.py"
AUDITOR_SPEC = importlib.util.spec_from_file_location(
    "_test_audit_readme_agents",
    AUDITOR_PATH,
)
assert AUDITOR_SPEC is not None and AUDITOR_SPEC.loader is not None
AUDITOR = importlib.util.module_from_spec(AUDITOR_SPEC)
sys.modules[AUDITOR_SPEC.name] = AUDITOR
AUDITOR_SPEC.loader.exec_module(AUDITOR)
audit_repository = AUDITOR.audit_repository
write_reports = AUDITOR.write_reports


def _write_pair(directory: Path, title: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "README.md").write_text(f"# {title}\n", encoding="utf-8")
    (directory / "AGENTS.md").write_text(
        f"# {title} agent guide\n",
        encoding="utf-8",
    )


def _make_repository(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    _write_pair(repo, "Repository")
    _write_pair(repo / "docs", "Documentation")
    return repo


def test_valid_minimal_repository_has_no_errors(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)

    result = audit_repository(repo)

    assert result["scope"]["directory_count"] == 2
    assert result["scope"]["file_count"] == 4
    assert result["finding_counts"]["error"] == 0


def test_existing_test_guide_requires_its_pair(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)
    test_dir = repo / "tests" / "unit" / "example"
    test_dir.mkdir(parents=True)
    (test_dir / "AGENTS.md").write_text("# Test agent guide\n", encoding="utf-8")

    result = audit_repository(repo)

    errors = [
        finding
        for finding in result["findings"]
        if finding["code"] == "missing_pair_member"
    ]
    assert errors == [
        {
            "severity": "error",
            "code": "missing_pair_member",
            "file": "tests/unit/example",
            "line": 1,
            "message": "Directory is missing README.md",
        }
    ]


def test_missing_script_and_skill_references_are_blocking(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)
    (repo / "README.md").write_text(
        "# Repository\n\n"
        "Run `uv run python scripts/missing.py`.\n"
        "Read `.claude/skills/missing/SKILL.md`.\n",
        encoding="utf-8",
    )

    result = audit_repository(repo)
    codes = {finding["code"] for finding in result["findings"]}

    assert "missing_python_command" in codes
    assert "missing_local_skill" in codes
    assert result["finding_counts"]["error"] == 2


def test_existing_relative_command_and_link_are_accepted(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)
    script = repo / "scripts" / "check.py"
    script.parent.mkdir()
    script.write_text("print('ok')\n", encoding="utf-8")
    guide = repo / "docs" / "guide.md"
    guide.write_text("# Guide\n", encoding="utf-8")
    (repo / "README.md").write_text(
        "# Repository\n\n"
        "Run `uv run python scripts/check.py` and read [the guide](docs/guide.md).\n",
        encoding="utf-8",
    )

    result = audit_repository(repo)

    assert result["finding_counts"]["error"] == 0


def test_uninitialized_submodule_link_is_accepted(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)
    (repo / ".gitmodules").write_text(
        '[submodule "vendor/project"]\n'
        "\tpath = vendor/project\n"
        "\turl = https://example.com/vendor/project.git\n",
        encoding="utf-8",
    )
    (repo / "README.md").write_text(
        "# Repository\n\nRead the [vendor guide](vendor/project/README.md).\n",
        encoding="utf-8",
    )

    result = audit_repository(repo)

    assert result["finding_counts"]["error"] == 0

    submodule = repo / "vendor" / "project"
    submodule.mkdir(parents=True)
    (submodule / ".git").write_text(
        "gitdir: ../../../.git/modules/vendor/project\n",
        encoding="utf-8",
    )

    initialized_result = audit_repository(repo)
    initialized_errors = [
        finding
        for finding in initialized_result["findings"]
        if finding["code"] == "broken_markdown_link"
    ]

    assert len(initialized_errors) == 1
    assert initialized_result["finding_counts"]["error"] == 1


def test_missing_relative_link_outside_submodule_is_blocking(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)
    (repo / "README.md").write_text(
        "# Repository\n\nRead the [missing guide](docs/missing.md).\n",
        encoding="utf-8",
    )

    result = audit_repository(repo)
    errors = [
        finding
        for finding in result["findings"]
        if finding["code"] == "broken_markdown_link"
    ]

    assert len(errors) == 1
    assert result["finding_counts"]["error"] == 1


def test_placeholder_script_names_are_not_treated_as_entry_points(
    tmp_path: Path,
) -> None:
    repo = _make_repository(tmp_path)
    (repo / "README.md").write_text(
        "# Repository\n\nUse `python your_script.py` while debugging.\n",
        encoding="utf-8",
    )

    result = audit_repository(repo)

    assert result["finding_counts"]["error"] == 0


def test_reports_are_portable_and_deterministic(tmp_path: Path) -> None:
    repo = _make_repository(tmp_path)
    result = audit_repository(repo)
    json_path = tmp_path / "audit.json"
    markdown_path = tmp_path / "audit.md"

    write_reports(
        result,
        json_path=json_path,
        markdown_path=markdown_path,
    )

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload == result
    assert str(tmp_path) not in json_path.read_text(encoding="utf-8")
    assert "# README / AGENTS audit" in markdown_path.read_text(encoding="utf-8")


def test_double_terminal_period_ignores_ellipses_and_fenced_code(
    tmp_path: Path,
) -> None:
    repo = _make_repository(tmp_path)
    (repo / "README.md").write_text(
        "# Repository\n\n"
        "Review this code...\n\n"
        "```python\n"
        'prompt = "Review this code..."\n'
        'note = "This sentence ends twice.."\n'
        "```\n\n"
        "~~~text\n"
        "Another double period..\n"
        "~~~\n",
        encoding="utf-8",
    )

    clean_result = audit_repository(repo)
    assert [
        finding
        for finding in clean_result["findings"]
        if finding["code"] == "double_terminal_period"
    ] == []
    assert clean_result["finding_counts"]["warning"] == 0

    (repo / "README.md").write_text(
        "# Repository\n\nThis sentence ends twice..\n",
        encoding="utf-8",
    )

    warn_result = audit_repository(repo)
    warnings = [
        finding
        for finding in warn_result["findings"]
        if finding["code"] == "double_terminal_period"
    ]
    assert len(warnings) == 1
    assert warnings[0]["line"] == 3


def test_external_command_marker_scopes_to_next_fenced_block_only(
    tmp_path: Path,
) -> None:
    repo = _make_repository(tmp_path)
    (repo / "README.md").write_text(
        "# Repository\n\n"
        "<!-- audit: external-command -->\n\n"
        "```bash\n"
        "uv run --no-sync python scripts/pipeline/stage_03_render.py\n"
        "uv run --no-sync python scripts/pipeline/stage_04_validate.py\n"
        "```\n",
        encoding="utf-8",
    )

    clean_result = audit_repository(repo)
    assert clean_result["finding_counts"]["error"] == 0

    (repo / "README.md").write_text(
        "# Repository\n\n"
        "<!-- audit: external-command -->\n"
        "```bash\n"
        "uv run --no-sync python scripts/pipeline/stage_03_render.py\n"
        "```\n\n"
        "```bash\n"
        "python scripts/unmarked_missing.py\n"
        "```\n\n"
        "Run `python scripts/inline_missing.py`.\n",
        encoding="utf-8",
    )

    result = audit_repository(repo)
    missing_commands = [
        finding
        for finding in result["findings"]
        if finding["code"] == "missing_python_command"
    ]
    assert len(missing_commands) == 2
    assert {finding["message"] for finding in missing_commands} == {
        "Documented Python entry point does not exist: scripts/unmarked_missing.py",
        "Documented Python entry point does not exist: scripts/inline_missing.py",
    }
