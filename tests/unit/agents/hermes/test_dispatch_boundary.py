"""Hermes local dispatch guardrails."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from tests.support.repo_paths import REPO_ROOT

from codomyrmex.agents.hermes._dispatch import filter_agent_names, spawn_agent

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit


def _repo_root() -> Path:
    return REPO_ROOT


def test_filter_agent_names_uses_role_prefixes() -> None:
    assert filter_agent_names(
        ["reviewer_fast", "writer"],
        {"review": ["reviewer"]},
        "review",
    ) == ["reviewer_fast"]


def test_spawn_agent_preserves_success_shape() -> None:
    result = spawn_agent(
        "review",
        "check this",
        agents={"reviewer_fast": lambda task: {"task": task}},
        capability_profile={"review": ["reviewer"]},
    )

    assert result["status"] == "success"
    assert result["role"] == "review"
    assert result["agent"] == "reviewer_fast"
    assert result["result"] == {"task": "check this"}


def test_spawn_agent_omitted_profile_preserves_unrestricted_default() -> None:
    invoked: list[str] = []

    def _worker(task: str) -> dict[str, str]:
        invoked.append(task)
        return {"task": task}

    result = spawn_agent(
        "review",
        "default dispatch",
        agents={"writer": _worker},
    )

    assert invoked == ["default dispatch"]
    assert result == {
        "status": "success",
        "role": "review",
        "agent": "writer",
        "result": {"task": "default dispatch"},
    }


def test_spawn_agent_denies_unmatched_profile_without_calling_agent() -> None:
    invoked: list[str] = []

    def _disallowed(task: str) -> dict[str, str]:
        invoked.append(task)
        return {"task": task}

    result = spawn_agent(
        "review",
        "check this",
        agents={"writer": _disallowed},
        capability_profile={"review": ["reviewer_"]},
    )

    assert invoked == []
    assert result["status"] == "error"
    assert result["role"] == "review"
    assert result["task"] == "check this"
    assert "error" in result
    assert "agent" not in result


@pytest.mark.parametrize(
    "capability_profile",
    [
        {},
        {"review": []},
        {"other_role": ["writer"]},
    ],
)
def test_spawn_agent_denies_empty_or_missing_role_profile_without_invocation(
    capability_profile: dict[str, list[str]],
) -> None:
    invoked: list[str] = []

    def _disallowed(task: str) -> dict[str, str]:
        invoked.append(task)
        return {"task": task}

    result = spawn_agent(
        "review",
        "restricted task",
        agents={"writer": _disallowed},
        capability_profile=capability_profile,
    )

    assert invoked == []
    assert result["status"] == "error"
    assert result["role"] == "review"
    assert result["task"] == "restricted task"
    assert "error" in result
    assert "agent" not in result


def test_filter_agent_names_handles_omitted_vs_supplied_profiles() -> None:
    assert filter_agent_names(["reviewer_fast", "writer"], None, "review") == [
        "reviewer_fast",
        "writer",
    ]
    assert filter_agent_names(["reviewer_fast", "writer"], {}, "review") == []
    assert (
        filter_agent_names(["reviewer_fast", "writer"], {"other": ["writer"]}, "review")
        == []
    )
    assert (
        filter_agent_names(["reviewer_fast", "writer"], {"review": []}, "review") == []
    )


def test_hermes_mcp_tools_do_not_import_orchestrator() -> None:
    text = (_repo_root() / "src/codomyrmex/agents/hermes/mcp_tools.py").read_text(
        encoding="utf-8"
    )
    assert "codomyrmex.orchestrator.integration" not in text
