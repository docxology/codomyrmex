"""Regression tests for SystemOpsMixin.run_command shell-injection hardening."""

from __future__ import annotations

import tempfile
from pathlib import Path

from codomyrmex.agents.claude.mixins.system_ops import SystemOpsMixin


def test_shell_metacharacters_are_not_interpreted() -> None:
    mixin = SystemOpsMixin()
    with tempfile.TemporaryDirectory() as tmpdir:
        marker = Path(tmpdir) / "injected"
        result = mixin.run_command(f"echo safe; touch {marker}", cwd=tmpdir)
        assert result["success"] is True
        assert not marker.exists()
        assert "safe;" in result["stdout"]


def test_subshell_expansion_is_not_interpreted() -> None:
    mixin = SystemOpsMixin()
    result = mixin.run_command("echo $(echo injected)")
    assert result["success"] is True
    assert "$(" in result["stdout"]
    assert "injected)" in result["stdout"]


def test_argv_list_and_explicit_shell_opt_in() -> None:
    mixin = SystemOpsMixin()
    assert mixin.run_command(["echo", "hello"])["stdout"].strip() == "hello"
    assert (
        mixin.run_command("echo hello", allow_shell=True)["stdout"].strip() == "hello"
    )
    try:
        mixin.run_command(["echo", "hi"], allow_shell=True)
    except ValueError as exc:
        assert "allow_shell" in str(exc)
    else:  # pragma: no cover - contract guard
        raise AssertionError("argv list must not enable shell mode")
