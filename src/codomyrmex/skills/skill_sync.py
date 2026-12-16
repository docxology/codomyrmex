import shutil
import subprocess
from pathlib import Path

from codomyrmex.logging_monitoring import get_logger

try:
    from codomyrmex.git_operations.core.git import clone_repository, pull_changes
except ImportError:
    # Fallback functions defined below
    def clone_repository(url: str, destination: str, branch: str | None = None) -> bool:
        """Fallback clone function."""
        try:
            cmd = ["git", "clone"]
            if branch:
                cmd.extend(["-b", branch])
            cmd.extend([url, str(destination)])
            subprocess.run(cmd, check=True, capture_output=True)
            return True
        except Exception as e:
            logger.warning("Failed to clone repository via fallback: %s", e)
            return False

    def pull_changes(repository_path: str) -> bool:
        """Fallback pull function."""
        try:
            subprocess.run(
                ["git", "pull"],
                cwd=repository_path,
                check=True,
                capture_output=True,
            )
            return True
        except Exception as e:
            logger.warning("Failed to pull changes via fallback: %s", e)
            return False


logger = get_logger(__name__)


class SkillSync:
    """Handles syncing with upstream vibeship-spawner-skills repository."""

    def __init__(
        self,
        upstream_dir: Path,
        upstream_repo: str,
        upstream_branch: str = "main",
    ):
        """
        Initialize SkillSync.

        Args:
            upstream_dir: Directory where upstream skills are stored
            upstream_repo: URL of upstream repository
            upstream_branch: Branch to track
        """
        self.upstream_dir = Path(upstream_dir)
        self.upstream_repo = upstream_repo
        self.upstream_branch = upstream_branch
        logger.info(
            "SkillSync initialized: %s, repo=%s, branch=%s",
            upstream_dir,
            upstream_repo,
            upstream_branch,
        )

    def clone_upstream(self, force: bool = False) -> bool:
        """
        Clone the upstream repository into a missing or empty directory.

        Args:
            force: If True, remove existing directory before cloning

        Returns:
            True if successful, False otherwise
        """
        if force and self.upstream_dir.exists():
            logger.info("Removing existing upstream directory: %s", self.upstream_dir)
            shutil.rmtree(self.upstream_dir)

        try:
            if (
                not force
                and self.upstream_dir.exists()
                and (
                    self.upstream_dir.is_symlink()
                    or not self.upstream_dir.is_dir()
                    or any(self.upstream_dir.iterdir())
                )
            ):
                logger.warning(
                    "Upstream path is not an empty directory: %s. "
                    "Use force=True to replace an existing directory.",
                    self.upstream_dir,
                )
                return False

            logger.info("Cloning upstream repository to %s", self.upstream_dir)
            self.upstream_dir.parent.mkdir(parents=True, exist_ok=True)

            success = clone_repository(
                self.upstream_repo, str(self.upstream_dir), self.upstream_branch
            )

            if success:
                logger.info("Successfully cloned upstream repository")
            else:
                logger.error("Failed to clone upstream repository")
            return success

        except Exception as e:
            logger.error("Error cloning upstream repository: %s", e)
            return False

    def _is_upstream_root(self) -> bool:
        """Check that the upstream directory is itself a Git worktree root."""
        if not self.upstream_dir.is_dir():
            return False

        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=self.upstream_dir,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            return result.returncode == 0 and self.upstream_dir.samefile(
                result.stdout.removesuffix("\n")
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            logger.warning("Failed to verify upstream Git worktree root: %s", e)
            return False

    def pull_upstream(self) -> bool:
        """
        Pull changes at the upstream Git root, or clone into a missing or empty directory.

        Returns:
            True if successful, False otherwise
        """
        if not self._is_upstream_root():
            return self.clone_upstream()

        try:
            logger.info("Pulling latest changes from upstream: %s", self.upstream_dir)
            success = pull_changes(repository_path=str(self.upstream_dir))

            if success:
                logger.info("Successfully pulled upstream changes")
            else:
                logger.error("Failed to pull upstream changes")
            return success

        except Exception as e:
            logger.error("Error pulling upstream changes: %s", e)
            return False

    def _query_git_status(self) -> dict:
        """Run git queries to get branch, changes, and last commit for upstream dir."""
        info: dict = {"branch": None, "has_changes": False, "last_commit": None}
        try:
            result = subprocess.run(
                ["git", "branch", "--show-current"],
                cwd=str(self.upstream_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            info["branch"] = result.stdout.strip()
            result = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(self.upstream_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            info["has_changes"] = bool(result.stdout.strip())
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(self.upstream_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            info["last_commit"] = result.stdout.strip()[:8]
        except Exception as e:
            logger.warning("Error checking upstream status: %s", e)
        return info

    def check_upstream_status(self) -> dict:
        """Check the status of the upstream repository.

        Returns:
            Dictionary with status information
        """
        status = {
            "exists": self.upstream_dir.exists(),
            "is_git_repo": False,
            "branch": None,
            "has_changes": False,
            "last_commit": None,
        }
        if not status["exists"] or not self._is_upstream_root():
            return status
        status["is_git_repo"] = True
        status.update(self._query_git_status())
        return status

    def get_upstream_version(self) -> str | None:
        """
        Get the current version/commit of the upstream repository.

        Returns:
            Commit hash or None if unavailable
        """
        if not self._is_upstream_root():
            return None

        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(self.upstream_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()
        except Exception as e:
            logger.warning("Error getting upstream version: %s", e)
            return None
