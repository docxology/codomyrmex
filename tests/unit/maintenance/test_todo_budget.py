"""Tests for the active TODO/FIXME marker budget gate."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "maintenance" / "todo_budget.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("codomyrmex_todo_budget", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_budget_config_and_report_are_current() -> None:
    module = _load_module()
    config = module.load_config(ROOT)
    total, counts = module.scan(ROOT, config)
    budget = int(str(config["max_active_markers"]))
    assert total <= budget, f"active marker count {total} exceeds budget {budget}"
    report = module.render_report(config, total, counts)
    tracked = (ROOT / module.REPORT_PATH).read_text(encoding="utf-8")
    assert tracked == report, "todo-marker-budget.md is stale; regenerate with --write"
    config_path = ROOT / module.CONFIG_PATH
    assert (
        json.loads(config_path.read_text(encoding="utf-8"))["schema"]
        == "codomyrmex-todo-budget/1"
    )


def test_allowlisted_detector_files_exist() -> None:
    module = _load_module()
    config = module.load_config(ROOT)
    for rel in config["allowlist_paths"]:
        assert (ROOT / rel).is_file(), rel
