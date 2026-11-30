"""pytest conftest for git_operations integration tests.

Excludes standalone demo scripts (not test files) from collection.
To run them directly: python test_github_operations_demo.py
"""

import pytest

collect_ignore = [
    "test_github_operations_demo.py",  # standalone demo script — run with python directly
    "test_real_github_repos.py",  # standalone demo script — run with python directly
]


@pytest.fixture(autouse=True)
def requires_working_git_init(git_init_creates_repository: None) -> None:
    """Error every test here when `git init` cannot create a repository (root conftest)."""
