"""Create throwaway Git repositories that cannot fall through to an enclosing one.

A session-wide identity (``GIT_CONFIG_GLOBAL`` pointing at a temporary config, or
``GIT_AUTHOR_*`` left in the environment) applies to every Git process the test
session starts, including one that outlives teardown and touches a repository the
test does not own. A temporary repository carries its identity in its own
``.git/config`` instead, so the identity is scoped to the repository that is
supposed to have it and nothing has to be patched for the whole process.

Git looks for a repository by walking up from the working directory. A temporary
directory that is not itself a repository (``git init`` failed, or a test uses a
non-repository on purpose) therefore resolves to whatever repository encloses the
temporary root, and branch, commit and config commands land there. The root
``tests/conftest.py`` stops that walk with ``GIT_CEILING_DIRECTORIES`` (see
:func:`isolate_from_parent_repositories`), and :func:`create_repository` refuses a
repository whose top level is not the requested path.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

TEST_IDENTITY_NAME = "Codomyrmex Tests"
TEST_IDENTITY_EMAIL = "tests@codomyrmex.dev"

CEILING_VARIABLE = "GIT_CEILING_DIRECTORIES"

_TIMEOUT = 60


class TemporaryRepositoryError(RuntimeError):
    """A temporary path is not its own Git repository, so Git would act elsewhere."""


def assert_contained(path: str | Path, root: str | Path) -> Path:
    """Return ``path`` resolved, refusing a target outside the test's own tree."""
    resolved = Path(path).resolve()
    boundary = Path(root).resolve()
    if resolved != boundary and not resolved.is_relative_to(boundary):
        raise AssertionError(
            f"{resolved} is outside the test's own tree {boundary}; "
            "a test must not operate on a repository it does not own"
        )
    return resolved


def isolate_from_parent_repositories(*roots: str | Path) -> str:
    """Stop Git's repository discovery from climbing out of ``roots``.

    Git never moves up into a directory listed in ``GIT_CEILING_DIRECTORIES``, so
    a command run anywhere below a root sees only repositories below that root.
    Both the given and the resolved spelling of each root are added (``/tmp`` and
    ``/private/tmp`` on macOS), after any ceilings the caller already set.

    Returns:
        The new value of ``GIT_CEILING_DIRECTORIES``.
    """
    inherited = os.environ.get(CEILING_VARIABLE, "")
    entries = [entry for entry in inherited.split(os.pathsep) if entry]
    added = []
    for root in roots:
        for spelling in (os.path.abspath(root), os.path.realpath(root)):
            if spelling not in entries and spelling not in added:
                added.append(spelling)
    value = os.pathsep.join([inherited, *added] if inherited else added)
    os.environ[CEILING_VARIABLE] = value
    return value


def repository_toplevel(path: str | Path) -> Path | None:
    """Return the resolved top level Git reports for ``path``, or None outside a repository."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=path,
            capture_output=True,
            text=True,
            check=False,
            timeout=_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return Path(result.stdout.strip()).resolve()


def require_own_repository(path: str | Path) -> Path:
    """Return ``path`` resolved when it is the top level of its own repository.

    Raises:
        TemporaryRepositoryError: Git resolves ``path`` to no repository or to an
            enclosing one, so Git commands run there would not act on ``path``.
    """
    resolved = Path(path).resolve()
    toplevel = repository_toplevel(resolved)
    if toplevel != resolved:
        found = "no repository" if toplevel is None else f"the repository at {toplevel}"
        raise TemporaryRepositoryError(
            f"{resolved} is not its own Git repository (Git resolves it to {found}); "
            "refusing to run Git commands that would act outside the test's tree"
        )
    return resolved


def probe_git_init(directory: str | Path) -> str | None:
    """Run ``git init`` in ``directory`` and report why it did not create a repository.

    Returns:
        None when ``directory`` is now the top level of its own repository,
        otherwise a sentence naming what went wrong.
    """
    try:
        result = subprocess.run(
            ["git", "init", "-q", str(directory)],
            capture_output=True,
            text=True,
            check=False,
            timeout=_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"`git init {directory}` could not run: {exc}"
    if result.returncode != 0:
        return (
            f"`git init {directory}` exited {result.returncode}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    try:
        require_own_repository(directory)
    except TemporaryRepositoryError as exc:
        return str(exc)
    return None


def initialize_repository(
    repository_path: str | Path,
    *,
    initial_commit: bool = True,
    root: str | Path | None = None,
    name: str = TEST_IDENTITY_NAME,
    email: str = TEST_IDENTITY_EMAIL,
) -> bool:
    """Initialise a temporary repository and give it a local commit identity.

    Args:
        repository_path: Directory to initialise. Created when absent.
        initial_commit: Create the README commit, as ``initialize_git_repository`` does.
        root: When given, the repository must live inside this directory.
        name: Local ``user.name`` for commits made in this repository.
        email: Local ``user.email`` for commits made in this repository.

    Returns:
        True when the repository was created, matching ``initialize_git_repository``.

    Raises:
        TemporaryRepositoryError: ``initialize_git_repository`` reported success but
            the path is not its own repository; the identity is not written, since
            ``git config`` would write it into whichever repository Git found.
    """
    from codomyrmex.git_operations import initialize_git_repository

    path = Path(repository_path)
    if root is not None:
        assert_contained(path, root)
    if not initialize_git_repository(str(path), initial_commit=initial_commit):
        return False
    require_own_repository(path)
    for key, value in (("user.name", name), ("user.email", email)):
        subprocess.run(
            ["git", "config", key, value],
            cwd=path,
            capture_output=True,
            text=True,
            check=True,
            timeout=_TIMEOUT,
        )
    return True


def create_repository(
    repository_path: str | Path,
    *,
    initial_commit: bool = True,
    root: str | Path | None = None,
) -> Path:
    """Initialise a temporary repository for a fixture, or raise.

    Fixtures use this instead of :func:`initialize_repository` so that a failed
    ``git init`` errors the test rather than letting it run against a directory
    Git would resolve to an enclosing repository.

    Returns:
        The resolved repository path.

    Raises:
        TemporaryRepositoryError: The repository could not be created at the path.
    """
    if not initialize_repository(
        repository_path, initial_commit=initial_commit, root=root
    ):
        raise TemporaryRepositoryError(
            f"could not initialise a Git repository at {repository_path}; "
            "see the codomyrmex.git_operations log for the git error"
        )
    return require_own_repository(repository_path)
