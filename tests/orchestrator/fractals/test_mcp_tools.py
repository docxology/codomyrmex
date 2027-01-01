"""Tests for fractals MCP tool."""

import json
import os
import subprocess
import sys

from tests.support.repo_paths import SRC_ROOT

from codomyrmex.orchestrator.fractals.mcp_tools import orchestrate_fractal_task


def test_mcp_tool_schema() -> None:
    """Verify tool adheres to signature correctly for MCP validation."""
    # We inspect the decorator meta
    assert hasattr(orchestrate_fractal_task, "_mcp_tool_meta")
    meta = orchestrate_fractal_task._mcp_tool_meta
    assert meta["category"] == "orchestrator"


def test_mcp_fractal_reports_failed_leaf(tmp_path) -> None:
    """Depth zero skips the planner. An unknown provider must never contact a service."""
    # The workspace uses tempfile.gettempdir(), which is cached per interpreter.
    # Start a fresh process so all workspace files live under tmp_path.
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "HOME": str(tmp_path),
        "USERPROFILE": str(tmp_path),
        "TMPDIR": str(tmp_path),
        "TEMP": str(tmp_path),
        "TMP": str(tmp_path),
        "PYTHONPATH": str(SRC_ROOT),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json
from pathlib import Path
from codomyrmex.orchestrator.fractals.mcp_tools import orchestrate_fractal_task

result = orchestrate_fractal_task("local task", max_depth=0, provider="unavailable")
Path("result.json").write_text(json.dumps(result), encoding="utf-8")
""",
        ],
        cwd=tmp_path,
        env=env,
        timeout=30,
        check=True,
    )
    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert result["subtasks_executed"] == 1, result
    assert result["final_tree_status"] == "failed"
    [leaf] = result["results"]
    assert leaf["task"] == "local task"
    assert leaf["status"] == "error"
    assert "Unknown executor provider" in leaf["message"]
