"""Offline checks of reporting steps, without running a workflow or posting issues."""

import json
import os
import subprocess
import sys

import pytest
import yaml
from tests.support.repo_paths import REPO_ROOT

pytestmark = pytest.mark.unit


def _step(workflow, job, name):
    path = REPO_ROOT / ".github" / "workflows" / f"{workflow}.yml"
    steps = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"][job]["steps"]
    return next(step for step in steps if step["name"] == name)


@pytest.mark.skipif(os.name != "posix", reason="Bash workflow")
@pytest.mark.parametrize(
    ("subject", "status"), [("docs: clarify setup", 0), ("oops", 1)]
)
def test_message_check_reports_invalid_subjects(minimal_git_repo, subject, status):
    step = _step("pre-commit", "commit-message-check", "Validate commit messages")
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", subject],
        cwd=minimal_git_repo,
        capture_output=True,
        check=True,
    )
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", step["run"]],
        cwd=minimal_git_repo,
        env={**os.environ, "BASE_SHA": "HEAD^", "HEAD_SHA": "HEAD"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == status, result.stderr
    assert subject in result.stdout
    if status:
        assert "Found 1 invalid commit" in result.stdout
        assert "All commit messages are valid" not in result.stdout


@pytest.mark.skipif(os.name != "posix", reason="Bash workflow")
@pytest.mark.parametrize("template", ["docstrings-mcp-tests", "custom"])
def test_dispatch_preserves_multiline_prompts(tmp_path, template):
    step = _step("jules-dispatch", "dispatch", "Generate task prompts")
    custom = 'Quoted "{MODULE}"\nEOF\n$HOME and a=b'
    output = tmp_path / "output"
    subprocess.run(
        ["bash", "-eo", "pipefail", "-c", step["run"]],
        env={
            **os.environ,
            "GITHUB_OUTPUT": str(output),
            "TASK_TEMPLATE": template,
            "CUSTOM_PROMPT": custom,
        },
        cwd=tmp_path,
        check=True,
    )
    header, *lines, end = output.read_text(encoding="utf-8").splitlines()
    assert header == f"template<<{end}"
    assert end and end not in lines
    if template == "custom":
        assert "\n".join(lines) == custom
    else:
        assert "{MODULE}" in lines[0]
        assert any(line.startswith("4. ") for line in lines)
    consumer = _step("jules-dispatch", "dispatch", "Create issues for each module")
    assert "steps.prompts.outputs.template" in consumer["env"]["TEMPLATE"]
    assert "steps.prompts.outputs.template" not in consumer["run"]


@pytest.mark.parametrize("populated", [False, True])
def test_license_inventory_requires_rows(tmp_path, populated):
    run = _step("security", "license-scan", "Generate license report")["run"]
    for kind in ("json", "markdown"):
        command = next(line for line in run.splitlines() if f"--format={kind}" in line)
        assert command.startswith("uv run --no-sync pip-licenses ")
        assert "|| true" not in command

    script = run.split("<<'PYTHON'\n", 1)[1].split("\nPYTHON", 1)[0]
    rows = [{"Name": "example", "License": "MIT"}] if populated else []
    (tmp_path / "licenses.json").write_text(json.dumps(rows), encoding="utf-8")
    (tmp_path / "licenses-pip.md").write_text("| example | MIT |", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    report = tmp_path / "license-report.md"
    if populated:
        assert result.returncode == 0, result.stderr
        assert "MIT: 1" in report.read_text(encoding="utf-8")
    else:
        assert result.returncode != 0
        assert "Missing license inventory" in result.stderr
        assert not report.exists()
