"""Exercise documentation scripts in a small source checkout outside the cwd."""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from codomyrmex.documentation.scripts.smart_template_engine import SmartTemplateEngine

pytestmark = pytest.mark.unit
SOURCE = Path(__file__).resolve().parents[3] / "src"


def _run_script(root, script, monkeypatch):
    relative = Path("codomyrmex/documentation/scripts") / script
    entry = root / "src" / relative
    entry.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE / relative, entry)
    monkeypatch.setenv("PYTHONPATH", str(SOURCE))
    return subprocess.run(
        [sys.executable, str(entry)],
        cwd=entry.parent,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )


def test_link_check_exit_status(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guide.md").write_text("[intro](intro.md)\n")
    broken = _run_script(tmp_path, "check_doc_links.py", monkeypatch)
    assert broken.returncode == 1
    assert "intro.md" in broken.stdout
    (docs / "intro.md").write_text("Introduction\n")
    clean = _run_script(tmp_path, "check_doc_links.py", monkeypatch)
    assert clean.returncode == 0, clean.stderr


def test_link_and_agents_audits_include_repository_root(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    (tmp_path / "README.md").write_text(
        "# Welcome\n[here](#welcome)\n[missing](missing.md)\n"
    )
    (tmp_path / "AGENTS.md").write_text("# Project\n")
    (docs / "AGENTS.md").write_text(
        "## Navigation Links\n- **Home**: [Project](../README.md)\n"
    )
    nested = tmp_path / "src" / "codomyrmex"
    nested.mkdir(parents=True)
    (nested / "README.md").write_text("[ok](../../README.md)\n")
    links = _run_script(tmp_path, "validate_links.py", monkeypatch)
    assert "missing.md" in links.stdout and "../../README.md" not in links.stdout
    assert "#welcome" not in links.stdout
    audit = _run_script(tmp_path, "audit_agents_filepaths.py", monkeypatch)
    assert audit.returncode == 0, audit.stderr
    report = tmp_path / "output" / "agents_filepath_audit.json"
    data = json.loads(report.read_text())
    assert [item["file"] for item in data["results"]] == ["AGENTS.md", "docs/AGENTS.md"]
    assert data["summary"]["broken_paths"] == 0
    assert str(tmp_path) not in report.read_text()


def test_code_example_audit_reads_checkout_docs(tmp_path, monkeypatch):
    missing = _run_script(tmp_path, "validate_code_examples.py", monkeypatch)
    assert missing.returncode != 0
    assert "docs" in missing.stderr
    report = tmp_path / "@output" / "code_examples_validation_report.json"
    assert not report.exists()
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guide.md").write_text("```python\nvalue =\n```\n")
    checked = _run_script(tmp_path, "validate_code_examples.py", monkeypatch)
    assert checked.returncode == 1
    data = json.loads(report.read_text())
    assert data["total_examples"] == data["invalid_syntax"] == 1
    assert data["examples"][0]["file_path"] == "docs/guide.md"
    assert data["complete"] and not data["processing_errors"]


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX directory permissions")
@pytest.mark.parametrize(
    "script",
    [
        "check_doc_links.py",
        "validate_code_examples.py",
        "validate_links.py",
        "audit_agents_filepaths.py",
    ],
)
def test_incomplete_walk_fails_then_inspects_restored_directory(
    tmp_path, monkeypatch, script
):
    docs = tmp_path / "docs"
    blocked = docs / "blocked"
    blocked.mkdir(parents=True)
    (docs / "AGENTS.md").write_text("```python\nx = 1\n```\n")
    (blocked / "AGENTS.md").write_text(
        "## Navigation Links\n- **Other**: [Other](missing.md)\n```python\nx =\n```\n"
    )
    reports = {
        "validate_code_examples.py": "@output/code_examples_validation_report.json",
        "audit_agents_filepaths.py": "output/agents_filepath_audit.json",
    }
    mode = stat.S_IMODE(blocked.stat().st_mode)
    blocked.chmod(0)
    try:
        if os.access(blocked, os.R_OK):
            pytest.skip("requires a runner without directory permission overrides")
        failed = _run_script(tmp_path, script, monkeypatch)
        assert failed.returncode == 1, failed.stderr
        assert "blocked" in failed.stdout + failed.stderr
        assert "All links" not in failed.stdout
        if script in reports:
            report = tmp_path / reports[script]
            data = json.loads(report.read_text())
            assert not data["complete"]
            assert data["processing_errors"] == ["docs/blocked"]
            assert str(tmp_path) not in report.read_text()
            if script == "validate_code_examples.py":
                assert data["total_examples"] == data["valid_syntax"] == 1
            else:
                assert data["summary"]["total_files"] == 1
    finally:
        blocked.chmod(mode)

    restored = _run_script(tmp_path, script, monkeypatch)
    if script in reports:
        data = json.loads((tmp_path / reports[script]).read_text())
        assert data["complete"] and not data["processing_errors"]
        if script == "validate_code_examples.py":
            assert restored.returncode == 1
            assert data["total_examples"] == 2
            assert data["invalid_syntax"] == 1
        else:
            assert data["summary"]["broken_paths"] == 1
    else:
        assert "missing.md" in restored.stdout


def test_unreadable_example_file_marks_report_incomplete(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "binary.md").write_bytes(b"\xff")
    result = _run_script(tmp_path, "validate_code_examples.py", monkeypatch)
    assert result.returncode == 1
    report = tmp_path / "@output" / "code_examples_validation_report.json"
    data = json.loads(report.read_text())
    assert not data["complete"]
    assert data["processing_errors"] == ["docs/binary.md"]
    assert str(tmp_path) not in report.read_text()


def test_template_engine_lists_only_public_module_functions(tmp_path):
    module = tmp_path / "example.py"
    module.write_text(
        "def public(number: int):\n"
        "    def nested(): pass\n"
        "async def fetch(number: int): pass\n"
        "async def _hidden(): pass\n"
        "def _private(): pass\n"
        "def __getattr__(name): pass\n"
        "class Renderer:\n"
        "    def __init__(self): pass\n"
        "    def render(self): pass\n"
    )
    engine = SmartTemplateEngine(tmp_path)
    analysis = engine.analyze_module(module)
    assert [f.signature for f in analysis.public_functions] == [
        "public(number: int)",
        "fetch(number: int)",
    ]
    assert analysis.public_functions[1].example == "asyncio.run(fetch(10))"
    example = engine.generate_readme_content(analysis)["api_functions"][1]["example"]
    assert example == "import asyncio\nresult = asyncio.run(fetch(10))"
