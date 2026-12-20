"""Tests for the Skills CLI and its local skill store."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml


@pytest.fixture
def skills_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Iterator[Path]:
    root = tmp_path / "skills"
    monkeypatch.setenv("CODOMYRMEX_SKILLS_DIR", str(root))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_TRACE", str(tmp_path / "git.trace"))
    # Stdout assertions should not depend on other tests configuring root logging.
    with caplog.at_level(logging.WARNING, logger="codomyrmex"):
        yield root


def _write_skill(root: Path, relative_path: str, content: str) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@pytest.mark.unit
def test_skills_cli_commands_expose_callable_handlers() -> None:
    from codomyrmex.skills import cli_commands

    commands = cli_commands()

    assert set(commands) == {"info", "list"}
    assert callable(commands["info"])
    assert callable(commands["list"])


@pytest.mark.unit
def test_skills_cli_info_uses_manager(
    skills_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from codomyrmex.skills import cli_commands

    cli_commands()["info"]()
    output = capsys.readouterr().out

    assert "Skills manager:" in output
    assert f"Skills directory: {skills_root}" in output
    assert "Upstream:" in output


@pytest.mark.unit
@pytest.mark.parametrize(
    ("args", "exit_status", "message"),
    [
        (["list"], 0, "No skills found"),
        (["list", "local"], 0, "No skills found in category 'local'"),
        (["search", "standalone"], 0, "No skills found matching 'standalone'"),
        (["get", "local", "missing"], 1, "Skill not found: local/missing"),
    ],
)
def test_skills_cli_missing_store(
    skills_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    exit_status: int,
    message: str,
) -> None:
    from codomyrmex.cli.core import main

    assert main(["skills", *args]) == exit_status

    output = capsys.readouterr()
    assert message in output.out
    assert "codomyrmex skills sync" in output.err
    assert str(skills_root / "upstream") in output.err
    assert not skills_root.exists()
    assert not (tmp_path / "git.trace").exists()


@pytest.mark.unit
def test_skills_cli_reads_custom_without_upstream(
    skills_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from codomyrmex.cli.core import main
    from codomyrmex.skills import cli_commands

    _write_skill(
        skills_root, "custom/local/example.yaml", "description: Standalone skill\n"
    )

    assert main(["skills", "list"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Found 1 skill(s):",
        "",
        "  local/example (custom)",
    ]

    cli_commands()["list"]()
    assert "  local/example\n" in capsys.readouterr().out

    assert main(["skills", "search", "STANDALONE"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Found 1 matching skill(s):",
        "",
        "  local/example (custom)",
    ]

    assert main(["skills", "get", "local", "example"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "description": "Standalone skill",
        "_source": "custom",
    }
    assert not (skills_root / "upstream").exists()
    assert not (tmp_path / "git.trace").exists()


@pytest.mark.unit
def test_skills_cli_empty_nested_custom_overrides_flat_and_upstream(
    skills_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from codomyrmex.cli.core import main

    _write_skill(
        skills_root, "upstream/local/example.yaml", "description: Shadowed upstream\n"
    )
    _write_skill(
        skills_root, "custom/local/example.yaml", "description: Shadowed flat\n"
    )
    _write_skill(skills_root, "custom/local/example/skill.yaml", "{}\n")
    _write_skill(
        skills_root, "upstream/other/example.yaml", "description: Other skill\n"
    )

    assert main(["skills", "list", "local"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Found 1 skill(s):",
        "",
        "  local/example (custom)",
    ]

    assert main(["skills", "search", "shadowed"]) == 0
    assert capsys.readouterr().out == "No skills found matching 'shadowed'\n"

    for suffix, load in ((".json", json.loads), (".yaml", yaml.safe_load)):
        destination = tmp_path / f"example{suffix}"
        args = ["skills", "get", "local", "example", "--output", str(destination)]
        assert main(args) == 0
        assert "Skill saved to" in capsys.readouterr().out
        assert load(destination.read_text(encoding="utf-8")) == {
            "_source": "custom",
            "_upstream_available": True,
        }

    assert not (tmp_path / "git.trace").exists()
