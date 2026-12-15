"""Tests for SkillSync using only temporary local Git repositories."""

import shutil
import subprocess
from pathlib import Path

import pytest

from codomyrmex.skills.skill_sync import SkillSync


@pytest.fixture
def git_dir(tmp_path, monkeypatch):
    """Use real Git without reading machine- or user-specific configuration."""
    if shutil.which("git") is None:
        pytest.skip("Git executable is unavailable")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    return tmp_path


def _git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _init_repo_with_commit(path: Path) -> str:
    """Create a local repository with a single commit and return its branch."""
    path.mkdir(parents=True)
    _git(path, "init")
    _git(path, "config", "user.email", "test@test.com")
    _git(path, "config", "user.name", "Test")
    (path / "README.md").write_text("# test\n")
    _git(path, "add", "README.md")
    _git(path, "commit", "-m", "init")
    return _git(path, "rev-parse", "--abbrev-ref", "HEAD")


# ---- Tests ----


@pytest.mark.unit
def test_check_upstream_status_not_exists(tmp_path):
    """Test checking status when upstream doesn't exist."""
    sync = SkillSync(tmp_path / "upstream", str(tmp_path / "origin"))

    status = sync.check_upstream_status()
    assert status["exists"] is False
    assert status["is_git_repo"] is False


def test_clone_upstream(git_dir):
    """Test cloning upstream repository from a local repo."""
    origin = git_dir / "origin"
    branch = _init_repo_with_commit(origin)

    upstream_dir = git_dir / "skills" / "upstream"
    sync = SkillSync(upstream_dir, str(origin), branch)

    result = sync.clone_upstream()
    assert result is True
    assert upstream_dir.exists()


def test_clone_upstream_force(git_dir):
    """Test force-cloning upstream repository."""
    origin = git_dir / "origin"
    branch = _init_repo_with_commit(origin)

    upstream_dir = git_dir / "skills" / "upstream"
    upstream_dir.mkdir(parents=True)
    stale_file = upstream_dir / "stale_file.txt"
    stale_file.write_text("stale")

    sync = SkillSync(upstream_dir, str(origin), branch)

    result = sync.clone_upstream(force=True)
    assert result is True
    assert upstream_dir.exists()
    assert not stale_file.exists()
    assert (upstream_dir / "README.md").read_text() == "# test\n"


def test_pull_upstream(git_dir):
    """Test pulling upstream changes from a real cloned repo."""
    origin = git_dir / "origin"
    branch = _init_repo_with_commit(origin)

    upstream_dir = git_dir / "skills" / "upstream"
    sync = SkillSync(upstream_dir, str(origin), branch)
    assert sync.clone_upstream()
    (origin / "README.md").write_text("# update\n")
    _git(origin, "commit", "-am", "update")

    result = sync.pull_upstream()
    assert result is True
    assert (upstream_dir / "README.md").read_text() == "# update\n"


def test_pull_upstream_not_git(git_dir):
    """Test cloning into an existing empty directory without force."""
    origin = git_dir / "origin"
    branch = _init_repo_with_commit(origin)

    upstream_dir = git_dir / "skills" / "upstream"
    upstream_dir.mkdir(parents=True)
    sync = SkillSync(upstream_dir, str(origin), branch)

    result = sync.pull_upstream()
    assert result is True
    assert (upstream_dir / "README.md").read_text() == "# test\n"


@pytest.mark.parametrize("nested", [False, True], ids=["plain", "inside-checkout"])
def test_pull_upstream_preserves_populated_non_checkout(git_dir, nested):
    origin = git_dir / "origin"
    branch = _init_repo_with_commit(origin)
    parent = git_dir / "project"
    if nested:
        _git(git_dir, "clone", str(origin), str(parent))
        (origin / "README.md").write_text("# upstream update\n")
        _git(origin, "commit", "-am", "update")

    upstream_dir = parent / "skills" / "upstream"
    upstream_dir.mkdir(parents=True)
    local_skill = upstream_dir / "local-skill.md"
    local_skill.write_text("# Preserve this skill\n")
    sync = SkillSync(upstream_dir, str(origin), branch)

    assert sync.check_upstream_status() == {
        "exists": True,
        "is_git_repo": False,
        "branch": None,
        "has_changes": False,
        "last_commit": None,
    }
    assert sync.get_upstream_version() is None
    assert sync.pull_upstream() is False
    assert local_skill.read_text() == "# Preserve this skill\n"
    if nested:
        assert (parent / "README.md").read_text() == "# test\n"


def test_get_upstream_version(git_dir):
    """Test status and version at the root of an upstream checkout."""
    origin = git_dir / "origin"
    branch = _init_repo_with_commit(origin)

    upstream_dir = git_dir / "skills" / "upstream"
    sync = SkillSync(upstream_dir, str(origin), branch)
    assert sync.clone_upstream()

    version = sync.get_upstream_version()
    assert isinstance(version, str)
    assert version == _git(origin, "rev-parse", "HEAD")
    assert sync.check_upstream_status() == {
        "exists": True,
        "is_git_repo": True,
        "branch": branch,
        "has_changes": False,
        "last_commit": version[:8],
    }
