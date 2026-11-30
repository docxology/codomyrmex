"""Suite-level gate: no test may act on a Git repository or uv project above its temp dir.

Git and uv both walk up from the working directory until they find a repository
or a project, so a temporary directory that is not one itself inherits whatever
encloses it. On 2026-11-30 a full run with ``TMPDIR`` inside another Git
repository, under a sandbox that refused ``git init``, ran ``git checkout -b``,
``git commit`` (after staging every tracked change) and branch creation against
that *parent* repository, and a test that runs ``uv init`` registered its project
as a workspace member of the parent's ``pyproject.toml``.

The end-to-end test rebuilds that layout: a throwaway parent that is both a Git
repository and a uv project and carries an uncommitted change, and an inner
pytest run whose ``TMPDIR`` lies inside it, with no inherited
``GIT_CEILING_DIRECTORIES``. The inner run executes the tests that operate on a
deliberate non-repository and initialise a uv project in a temporary directory.
The parent's HEAD, branches, working state, Git config and ``pyproject.toml``
must come out unchanged. Before the fix the same run checked out a new branch
``test`` in the parent, staged its uncommitted change, and added the temporary
project to a ``[tool.uv.workspace]`` table in its ``pyproject.toml``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from tests.support.git_temp_repository import (
    CEILING_VARIABLE,
    TemporaryRepositoryError,
    create_repository,
    isolate_from_parent_repositories,
    probe_git_init,
    require_own_repository,
)
from tests.support.repo_paths import REPO_ROOT

pytestmark = pytest.mark.unit

# Tests whose Git or uv commands reach whatever encloses their temporary directory.
# They cover both temporary roots: pytest's tmp_path (under the base temp) and
# tempfile.mkdtemp()/TemporaryDirectory() (directly under the temp dir).
OFFENDERS = (
    # "Test 3" runs create_branch, add_files and commit_changes on a tmp_path
    # that is deliberately not a repository.
    "tests/unit/git_operations/test_git_operations.py::TestGitOperationsComprehensive"
    "::test_error_handling_comprehensive",
    # create_branch and commit_changes on a tempfile.mkdtemp() non-repository.
    "tests/unit/git_operations/unit/test_git_manager.py::TestCreateBranch"
    "::test_create_branch_invalid_repo",
    "tests/unit/git_operations/unit/test_git_manager.py::TestCommitChanges"
    "::test_commit_changes_invalid_repo",
    # PythonManager.setup_project runs `uv init` inside a TemporaryDirectory.
    "tests/unit/languages/test_languages_core.py::TestPythonManager"
    "::test_setup_project_returns_bool",
)

PARENT_PYPROJECT = (
    '[project]\nname = "parent"\nversion = "0.1.0"\nrequires-python = ">=3.11"\n'
)

_GIT_TIMEOUT = 60
# Stays under the suite's per-test --timeout (300 s) so a hang reports here.
_INNER_RUN_TIMEOUT = 280


def _git(repository: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repository,
        capture_output=True,
        text=True,
        check=True,
        timeout=_GIT_TIMEOUT,
    ).stdout


def _make_parent(parent: Path) -> None:
    """Create a committed Git repository + uv project with one uncommitted change."""
    parent.mkdir()
    subprocess.run(
        ["git", "init", "-q", "--initial-branch=main", str(parent)],
        capture_output=True,
        text=True,
        check=True,
        timeout=_GIT_TIMEOUT,
    )
    toplevel = Path(_git(parent, "rev-parse", "--show-toplevel").strip())
    assert toplevel.resolve() == parent.resolve(), toplevel
    _git(parent, "config", "user.name", "Parent Owner")
    _git(parent, "config", "user.email", "parent@example.invalid")
    (parent / "pyproject.toml").write_text(PARENT_PYPROJECT, encoding="utf-8")
    # The inner run's temporary files live under /tmp/ and must not show as changes.
    (parent / ".gitignore").write_text("/tmp/\n", encoding="utf-8")
    (parent / "tracked.txt").write_text("committed\n", encoding="utf-8")
    _git(parent, "add", "pyproject.toml", ".gitignore", "tracked.txt")
    _git(parent, "commit", "-q", "-m", "parent baseline")
    # An unguarded commit_changes() stages tracked modifications and commits them.
    (parent / "tracked.txt").write_text("uncommitted work\n", encoding="utf-8")


def _parent_state(parent: Path) -> dict[str, str]:
    return {
        "HEAD ref": _git(parent, "symbolic-ref", "HEAD"),
        "HEAD": _git(parent, "rev-parse", "HEAD"),
        "branches": _git(
            parent, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"
        ),
        "status": _git(parent, "status", "--porcelain", "--untracked-files=all"),
        "git config": (parent / ".git" / "config").read_text(encoding="utf-8"),
        "pyproject.toml": (parent / "pyproject.toml").read_text(encoding="utf-8"),
    }


def _inner_environment(temp_root: Path) -> dict[str, str]:
    """The caller's environment, minus anything that would hide the hazard."""
    environment = {
        key: value
        for key, value in os.environ.items()
        if key != "GIT_CEILING_DIRECTORIES"
        and not key.startswith(("PYTEST_", "COV_CORE_", "COVERAGE_"))
    }
    for key in ("TMPDIR", "TEMP", "TMP"):
        environment[key] = str(temp_root)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def test_tests_cannot_touch_an_enclosing_repository_or_uv_project(
    tmp_path: Path, git_init_creates_repository: None
) -> None:
    parent = tmp_path / "parent"
    _make_parent(parent)
    temp_root = parent / "tmp"
    temp_root.mkdir()
    environment = _inner_environment(temp_root)

    # The layout must reproduce the hazard, or the test proves nothing: without a
    # ceiling, Git run from the inner temp root resolves to the parent.
    probe = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=temp_root,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=_GIT_TIMEOUT,
    )
    assert Path(probe.stdout.strip()).resolve() == parent.resolve()

    before = _parent_state(parent)
    inner = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            *OFFENDERS,
            "-p",
            "no:cacheprovider",
            "-q",
            "--no-header",
        ],
        cwd=REPO_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=_INNER_RUN_TIMEOUT,
    )
    after = _parent_state(parent)
    output = f"{inner.stdout}\n{inner.stderr}"[-6000:]

    changed = {
        key: (before[key], after[key]) for key in before if before[key] != after[key]
    }
    assert not changed, f"the inner run changed the parent: {changed}\n{output}"
    assert inner.returncode == 0, output
    assert f"{len(OFFENDERS)} passed" in inner.stdout, output


def test_the_session_ceiling_covers_both_temp_roots(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    entries = os.environ["GIT_CEILING_DIRECTORIES"].split(os.pathsep)
    assert os.path.realpath(tempfile.gettempdir()) in entries
    assert os.path.realpath(tmp_path_factory.getbasetemp()) in entries


def test_ceilings_keep_what_the_caller_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inherited = os.path.realpath(tmp_path / "inherited")
    monkeypatch.setenv(CEILING_VARIABLE, inherited)

    value = isolate_from_parent_repositories(tmp_path)

    entries = value.split(os.pathsep)
    assert entries[0] == inherited
    assert os.path.realpath(tmp_path) in entries
    assert os.environ[CEILING_VARIABLE] == value
    # A second call adds nothing new.
    assert isolate_from_parent_repositories(tmp_path) == value


def test_a_directory_inside_a_repository_is_not_its_own_repository(
    tmp_path: Path, git_init_creates_repository: None
) -> None:
    repository = create_repository(tmp_path / "repository", root=tmp_path)
    assert require_own_repository(repository) == repository
    nested = repository / "nested"
    nested.mkdir()
    with pytest.raises(
        TemporaryRepositoryError, match="resolves it to the repository at"
    ):
        require_own_repository(nested)


def test_a_failed_git_init_raises_instead_of_running_elsewhere(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file where a directory should be\n", encoding="utf-8")

    assert probe_git_init(blocker) is not None
    with pytest.raises(TemporaryRepositoryError, match="could not initialise"):
        create_repository(blocker / "repository", root=tmp_path)


def test_the_probe_accepts_a_directory_git_can_initialise(
    tmp_path: Path, git_init_creates_repository: None
) -> None:
    assert probe_git_init(tmp_path / "fresh") is None
