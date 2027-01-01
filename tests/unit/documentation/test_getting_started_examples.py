"""Check the documented entry points against the installed APIs offline."""

import ast
import inspect
import re

import pytest
from tests.support.repo_paths import REPO_ROOT

pytestmark = pytest.mark.unit
GUIDES = REPO_ROOT / "docs" / "getting-started"


def test_quickstart_plot_arguments(tmp_path, monkeypatch):
    """Use the guide's keyword arguments without evaluating arbitrary Markdown."""
    monkeypatch.setenv("MPLBACKEND", "Agg")
    pytest.importorskip("matplotlib")
    from codomyrmex.data_visualization import create_bar_chart, create_line_plot

    guide = (GUIDES / "quickstart.md").read_text(encoding="utf-8")
    blocks = re.findall(r"\x60{3}python\n(.*?)\n\x60{3}", guide, re.DOTALL)
    block = next(code for code in blocks if "sine_wave.png" in code)
    samples = {
        "x": [0, 1],
        "y1": [0, 0.84],
        "languages": ["A", "B"],
        "popularity": [1, 2],
    }
    for fn in (create_line_plot, create_bar_chart):
        call = next(
            node
            for node in ast.walk(ast.parse(block))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == fn.__name__
        )
        kwargs = {
            kw.arg: samples[kw.value.id]
            if isinstance(kw.value, ast.Name)
            else ast.literal_eval(kw.value)
            for kw in call.keywords
        }
        target = tmp_path / kwargs["output_path"]
        assert target.parent == tmp_path
        kwargs["output_path"] = str(target)
        assert fn(**kwargs) is not None
        assert target.read_bytes().startswith(b"\x89PNG")


def test_documented_imports_and_sandbox_status():
    from codomyrmex.agents.ai_code_editing import (
        generate_code_snippet,
        validate_api_keys,
    )
    from codomyrmex.coding import execute_code
    from codomyrmex.coding.static_analysis import run_pyrefly

    guide = (GUIDES / "quickstart.md").read_text(encoding="utf-8")
    assert (
        "from codomyrmex.agents.ai_code_editing import generate_code_snippet" in guide
    )
    assert "run_pyrefly_analysis" not in guide
    inspect.signature(generate_code_snippet).bind("test", "python")
    inspect.signature(run_pyrefly).bind("src/")
    assert isinstance(validate_api_keys(), dict)
    # A rejected language exercises the result schema without requiring Docker.
    result = execute_code("unsupported-language", "print(42)")
    assert result["status"] == "setup_error"
    assert "success" not in result
    for filename in ("installation.md", "setup.md"):
        text = (GUIDES / filename).read_text(encoding="utf-8")
        assert "from codomyrmex.agents.ai_code_editing import validate_api_keys" in text
        assert "result['success']" not in text
        assert "result['status'] == 'success'" in text


def test_documented_cli_commands():
    from codomyrmex.cli.core import Cli

    reference = (REPO_ROOT / "docs/reference/cli.md").read_text(encoding="utf-8")
    guide = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    for command in ("test", "demo", "analyze code", "build project"):
        assert f"codomyrmex {command}" in reference
        assert f"codomyrmex {command}" in guide
        target = Cli
        for part in command.split():
            target = getattr(target, part)
        assert callable(target)
    assert "codomyrmex module " not in reference
