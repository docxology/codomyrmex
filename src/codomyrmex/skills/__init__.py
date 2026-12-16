"""Skills Module for Codomyrmex

This module provides integration with the vibeship-spawner-skills repository,
enabling skill management, syncing with upstream, and support for custom skills.
"""

import contextlib
import os
from pathlib import Path

# Shared schemas for cross-module interop
with contextlib.suppress(ImportError):
    from codomyrmex.validation.schemas import Result, ResultStatus

# New submodule exports
from . import (
    arscontexta,
    composition,
    discovery,
    execution,
    marketplace,
    mcp_tools,
    permissions,
    testing,
    versioning,
)
from .hermes_skill_bridge import HermesSkillBridge, HermesSkillEntry
from .skill_loader import SkillLoader
from .skill_registry import SkillRegistry
from .skill_runner import list_runnable_skills, run_skill, run_skill_by_name
from .skill_sync import SkillSync
from .skills_manager import SkillsManager


def cli_commands():
    """Return CLI commands for the skills module."""

    def _list_skills():
        """list available skills."""
        try:
            manager = get_skills_manager()
            skills = manager.list_skills()
            for skill in skills:
                category = skill.get("category", "?")
                name = skill.get("name", "?")
                print(f"  {category}/{name}")
        except Exception as _exc:
            print("Skills: use SkillRegistry to discover available skills")

    def _info_skill():
        """Show skill info."""
        try:
            manager = get_skills_manager()
            print(f"Skills manager: {manager}")
            print(f"Skills directory: {manager.skills_dir}")
            print(f"Upstream: {DEFAULT_UPSTREAM_REPO}")
            print(f"Branch: {DEFAULT_UPSTREAM_BRANCH}")
        except Exception as _exc:
            print(
                f"Skills upstream: {DEFAULT_UPSTREAM_REPO} ({DEFAULT_UPSTREAM_BRANCH})"
            )

    return {
        "list": _list_skills,
        "info": _info_skill,
    }


__all__ = [
    "HermesSkillBridge",
    "HermesSkillEntry",
    "SkillLoader",
    "SkillRegistry",
    "SkillSync",
    "SkillsManager",
    "arscontexta",
    "cli_commands",
    "composition",
    "discovery",
    "execution",
    "get_skills_manager",
    "list_runnable_skills",
    "marketplace",
    "mcp_tools",
    "permissions",
    "run_skill",
    "run_skill_by_name",
    "testing",
    "versioning",
]

# Default configuration
DEFAULT_UPSTREAM_REPO = "https://github.com/vibeforge1111/vibeship-spawner-skills"
DEFAULT_UPSTREAM_BRANCH = "main"
DEFAULT_SKILLS_DIR = Path(__file__).parent / "skills"


def get_skills_manager(
    skills_dir: Path | None = None,
    upstream_repo: str | None = None,
    upstream_branch: str | None = None,
    auto_sync: bool = False,
) -> SkillsManager:
    """
    Get a configured SkillsManager instance.

    Args:
        skills_dir: Skills storage directory. Defaults to CODOMYRMEX_SKILLS_DIR
            when set, otherwise the module's skills/ directory.
        upstream_repo: Upstream repository URL
        upstream_branch: Upstream branch to track
        auto_sync: Whether to auto-sync on initialization

    Returns:
        Configured SkillsManager instance
    """
    if skills_dir is None:
        configured_dir = os.getenv("CODOMYRMEX_SKILLS_DIR")
        skills_dir = Path(configured_dir) if configured_dir else DEFAULT_SKILLS_DIR
    if upstream_repo is None:
        upstream_repo = DEFAULT_UPSTREAM_REPO
    if upstream_branch is None:
        upstream_branch = DEFAULT_UPSTREAM_BRANCH

    return SkillsManager(
        skills_dir=skills_dir,
        upstream_repo=upstream_repo,
        upstream_branch=upstream_branch,
        auto_sync=auto_sync,
    )
