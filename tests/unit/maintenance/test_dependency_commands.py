"""Dependency diagnostics against small local source trees."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from codomyrmex.maintenance.deps.dependency_analyzer import DependencyAnalyzer

pytestmark = pytest.mark.unit
SOURCE = Path(__file__).resolve().parents[3] / "src"


def _run_script(root, script, monkeypatch, source_dir="src"):
    relative = Path("codomyrmex/maintenance/deps") / script
    entry = root / source_dir / relative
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


def test_import_edges_in_overlapping_cycles(tmp_path):
    for module, targets in {
        "a": ["b"],
        "b": ["c", "leaf"],
        "c": ["a", "d"],
        "d": ["c"],
        "leaf": ["external"],
        "caller": ["c"],
    }.items():
        path = tmp_path / "src" / "codomyrmex" / module
        path.mkdir(parents=True)
        (path / "code.py").write_text(
            "".join(f"import codomyrmex.{target}\n" for target in targets)
        )
    analyzer = DependencyAnalyzer(tmp_path)
    results = analyzer.analyze()
    assert results["circular_dependencies"] == [
        ("a", "b"),
        ("b", "c"),
        ("c", "a"),
        ("c", "d"),
        ("d", "c"),
    ]
    assert results["summary"]["circular_count"] == 5
    assert "`a` → `b`" in analyzer.generate_report()
    assert "b -.->|circular| c" in analyzer.generate_mermaid_graph()


def test_package_and_relative_imports_contribute_only_cross_module_edges(tmp_path):
    source = tmp_path / "src" / "codomyrmex"
    for name, content in {
        "alpha/__init__.py": "from codomyrmex import beta as second\n",
        "beta/nested/code.py": "from ...gamma.core import value\n",
        "gamma/core.py": "from .. import alpha\n",
        "logging_monitoring/formatter.py": "class Formatter: pass\n",
        "logging_monitoring/audit/code.py": (
            "from codomyrmex.logging_monitoring.formatter import Formatter\n"
            "from ..formatter import Formatter\n"
        ),
        "empty/README.md": "# No Python module\n",
        "examples/test_example.py": "import codomyrmex.alpha\n",
    }.items():
        file = source / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    analyzer = DependencyAnalyzer(tmp_path)
    result = analyzer.analyze()
    assert result["modules"] == ["alpha", "beta", "gamma", "logging_monitoring"]
    assert result["circular_dependencies"] == [
        ("alpha", "beta"),
        ("beta", "gamma"),
        ("gamma", "alpha"),
    ]
    assert result["imports"]["logging_monitoring"] == []
    assert result["violations"] == []
    (source / "alpha" / "__init__.py").unlink()
    rescanned = analyzer.analyze()
    assert "alpha" not in rescanned["modules"]
    assert rescanned["circular_dependencies"] == []


def test_analyzer_cli_resolves_source_and_report_from_script(tmp_path, monkeypatch):
    module = tmp_path / "src" / "codomyrmex" / "example"
    module.mkdir(parents=True)
    (module / "example.py").write_text("value = 1\n")
    run = _run_script(tmp_path, "dependency_analyzer.py", monkeypatch)
    assert run.returncode == 0, run.stderr
    report = tmp_path / "docs" / "modules" / "dependency-analysis.md"
    assert "| example |" in report.read_text()
    assert not (tmp_path / "src" / "docs").exists()


@pytest.mark.parametrize("empty_source", ["missing", "empty", "docs_only"])
def test_analyzer_cli_refuses_missing_or_empty_source(
    tmp_path, monkeypatch, empty_source
):
    source = tmp_path / "src" / "codomyrmex"
    if empty_source != "missing":
        source.mkdir(parents=True)
    if empty_source == "docs_only":
        (source / "example").mkdir()
        (source / "example/README.md").write_text("# Only a guide\n")
    run = _run_script(tmp_path, "dependency_analyzer.py", monkeypatch, "installed")
    assert run.returncode == 2
    assert "No modules" in run.stderr
    assert not (tmp_path / "docs").exists()


def test_consolidator_cli_finds_requirements_and_creates_report(tmp_path, monkeypatch):
    module = tmp_path / "src" / "codomyrmex" / "example"
    module.mkdir(parents=True)
    (module / "requirements.txt").write_text("example-lib>=1.0\nalready_here>=1.2\n")
    run = _run_script(tmp_path, "dependency_consolidator.py", monkeypatch)
    assert run.returncode == 2
    assert "pyproject.toml" in run.stderr
    assert "Traceback" not in run.stderr
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "sample"\ndependencies = ["Already-Here[extra]>=1.0"]\n'
    )
    run = _run_script(tmp_path, "dependency_consolidator.py", monkeypatch)
    assert run.returncode == 0, run.stderr
    report = tmp_path / "tools" / "dependency_consolidation_report.md"
    text = report.read_text()
    assert "example-lib>=1.0" in text
    assert "already_here" not in text
    assert "src/codomyrmex/maintenance/deps/dependency_consolidator.py" in text
    assert "--update" not in run.stdout
