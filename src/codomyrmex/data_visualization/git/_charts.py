"""Mixin for Git tree, branch, and commit activity chart visualizations."""

import os
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import matplotlib.dates as mdates
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

from codomyrmex.data_visualization.utils import apply_common_aesthetics, save_plot
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)

# Conditional import of git_operations
try:
    from codomyrmex.git_operations.core.git import (
        get_commit_history,
        get_current_branch,
        is_git_repository,
    )

    _GIT_OPS = True
except ImportError:
    _GIT_OPS = False


def _parse_commit_date(date_str: str) -> datetime | None:
    """Parse ISO dates and git's default ``%ad`` format (``Wed Oct 7 18:00:00 2026 +0000``)."""
    if not isinstance(date_str, str) or not date_str:
        return None
    try:
        return datetime.fromisoformat(date_str)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%a %b %d %H:%M:%S %Y %z"):
        try:
            return datetime.strptime(date_str if "%z" in fmt else date_str[:19], fmt)
        except ValueError:
            continue
    return None


_SAMPLE_TITLE_PREFIX = "[SAMPLE DATA]"
_SAMPLE_BANNER_TEXT = "SAMPLE DATA — synthetic commits, not repository history"


def _format_sample_title(title: str) -> str:
    """Prefix *title* with a sample marker unless one is already prominent."""
    clean_title = title.strip() if isinstance(title, str) else ""
    if not clean_title:
        return _SAMPLE_TITLE_PREFIX
    if "sample" in clean_title.lower():
        return clean_title
    return f"{_SAMPLE_TITLE_PREFIX} {clean_title}"


def _annotate_sample_figure(fig: Any) -> None:
    """Add an unmistakable sample-data banner to *fig*."""
    fig.text(
        0.5,
        0.99,
        _SAMPLE_BANNER_TEXT,
        ha="center",
        va="top",
        fontsize=9,
        fontweight="bold",
        color="#8B0000",
        bbox={
            "boxstyle": "round,pad=0.25",
            "facecolor": "#FFF3CD",
            "edgecolor": "#D39E00",
            "alpha": 0.95,
        },
    )


def _save_chart_figure(
    fig: Any,
    output_path: str | os.PathLike[str],
    *,
    metadata: dict[str, str],
) -> None:
    """Save *fig* with PNG text metadata when writing PNG, otherwise use ``save_plot``."""
    target = Path(output_path)
    suffix = target.suffix.lower()
    if suffix in {"", ".png"}:
        target.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(
            target,
            format="png",
            dpi=150,
            bbox_inches="tight",
            metadata=metadata,
        )
        logger.info("Plot saved successfully to %s", target)
        return
    save_plot(fig, str(target))


def _validate_repository_path(repository_path: str | os.PathLike[str]) -> str | None:
    """Return validated repository path string, or None when invalid/inaccessible."""
    try:
        path_str = os.fspath(repository_path)
    except TypeError:
        logger.error("Invalid repository path: %r", repository_path)
        return None
    if not isinstance(path_str, str) or not path_str.strip():
        logger.error("Repository path must be a non-empty path")
        return None
    if not _GIT_OPS:
        logger.error("Git operations module not available for %s", path_str)
        return None
    if not os.path.isdir(path_str) or not os.access(path_str, os.R_OK | os.X_OK):
        logger.error("Repository path %s is absent or inaccessible", path_str)
        return None
    if not is_git_repository(path_str):
        logger.error("Path %s is not a Git repository", path_str)
        return None
    return path_str


class GitChartsMixin:
    """Tree/branch PNG, Mermaid tree, and commit-activity chart generation.

    Requires ``mermaid_generator``, ``colors``, ``_get_branch_color``,
    and ``_generate_sample_commits`` from the host class.
    """

    def visualize_git_tree_png(
        self,
        repository_path: str | os.PathLike[str] | None = None,
        branches: list[dict[str, Any]] | None = None,
        commits: list[dict[str, Any]] | None = None,
        title: str = "Git Tree Visualization",
        output_path: str | os.PathLike[str] | None = None,
        show_plot: bool = False,
        figure_size: tuple[int, int] = (12, 8),
        max_commits: int = 20,
        *,
        sample: bool = False,
    ) -> bool:
        """Create a PNG visualization of Git tree/branches using matplotlib.

        Requires either ``repository_path``, explicit ``branches`` and ``commits``,
        or ``sample=True`` (never combined with real inputs). Empty, invalid,
        absent, or inaccessible inputs return ``False`` without emitting a file.
        """
        logger.debug("Creating Git tree PNG visualization: %s", title)

        if isinstance(max_commits, bool) or max_commits <= 0:
            logger.error("max_commits must be positive, got %s", max_commits)
            return False
        if not isinstance(sample, bool):
            logger.error("sample must be a bool, got %r", sample)
            return False

        has_repo = repository_path is not None
        has_explicit = branches is not None or commits is not None

        if sample:
            if has_repo or has_explicit:
                logger.error(
                    "Ambiguous inputs: sample=True cannot be combined with "
                    "repository_path, branches, or commits"
                )
                return False
        else:
            if has_repo and has_explicit:
                logger.error(
                    "Ambiguous inputs: repository_path cannot be combined with "
                    "explicit branches or commits"
                )
                return False
            if not has_repo and not has_explicit:
                logger.warning(
                    "No repository_path or explicit branches/commits provided; "
                    "pass sample=True for synthetic sample data"
                )
                return False

        fig = None
        try:
            if sample:
                resolved_branches: list[dict[str, Any]] = [
                    {"name": "main", "commits": 8},
                    {"name": "develop", "commits": 5},
                    {"name": "feature/sample", "commits": 3},
                ]
                resolved_commits: list[dict[str, Any]] = self._generate_sample_commits()
                effective_title = _format_sample_title(title)
                data_source = "sample"
            elif has_repo:
                assert repository_path is not None
                valid_repo = _validate_repository_path(repository_path)
                if valid_repo is None:
                    return False

                commits_data = get_commit_history(max_commits, valid_repo)
                if not commits_data:
                    logger.warning("Repository %s has no commit history", valid_repo)
                    return False

                current_branch = get_current_branch(valid_repo)
                branch_label = current_branch or "HEAD"

                resolved_commits = [
                    {
                        "hash": commit["hash"][:8],
                        "message": commit["message"],
                        "author_name": commit["author_name"],
                        "date": commit["date"],
                        "branch": branch_label,
                    }
                    for commit in commits_data
                ]
                resolved_branches = [
                    {"name": branch_label, "commits": len(resolved_commits)}
                ]
                effective_title = title
                data_source = "repository"
            else:
                if (
                    not isinstance(branches, list)
                    or not isinstance(commits, list)
                    or not branches
                    or not commits
                ):
                    logger.warning(
                        "Both non-empty branches and commits lists are required "
                        "when rendering explicit Git tree data"
                    )
                    return False
                if any(
                    not isinstance(branch, dict) or not branch.get("name")
                    for branch in branches
                ) or any(not isinstance(commit, dict) for commit in commits):
                    logger.error(
                        "Invalid branch or commit entries provided for Git tree PNG"
                    )
                    return False
                resolved_branches = branches
                resolved_commits = commits
                effective_title = title
                data_source = "explicit"

            fig, ax = plt.subplots(figsize=figure_size)

            branch_y_positions = {}
            for i, branch in enumerate(resolved_branches):
                branch_name = branch["name"]
                y_pos = len(resolved_branches) - i - 1
                branch_y_positions[branch_name] = y_pos

                color = self._get_branch_color(branch_name)
                ax.axhline(y=y_pos, color=color, linewidth=2, alpha=0.3)
                ax.text(
                    -0.5,
                    y_pos,
                    branch_name,
                    fontweight="bold",
                    color=color,
                    va="center",
                    ha="right",
                )

            default_branch = resolved_branches[0]["name"]
            displayed_commits = resolved_commits[:max_commits]
            for i, commit in enumerate(displayed_commits):
                branch = commit.get("branch", default_branch)
                y_pos = branch_y_positions.get(branch, 0)
                x_pos = i

                color = self._get_branch_color(branch)
                ax.scatter(x_pos, y_pos, color=color, s=100, zorder=3)
                ax.text(
                    x_pos,
                    y_pos - 0.15,
                    commit.get("hash", ""),
                    fontsize=8,
                    ha="center",
                    va="top",
                )
                message = commit.get("message", "")[:30]
                ax.text(
                    x_pos,
                    y_pos + 0.15,
                    message,
                    fontsize=8,
                    ha="center",
                    va="bottom",
                    rotation=45,
                )

            for i in range(1, len(displayed_commits)):
                prev_commit = displayed_commits[i - 1]
                curr_commit = displayed_commits[i]
                prev_branch = prev_commit.get("branch", default_branch)
                curr_branch = curr_commit.get("branch", default_branch)

                prev_y = branch_y_positions.get(prev_branch, 0)
                curr_y = branch_y_positions.get(curr_branch, 0)
                ax.plot([i - 1, i], [prev_y, curr_y], "k-", alpha=0.5, zorder=1)

            apply_common_aesthetics(
                ax, effective_title, "Commits (timeline →)", "Branches"
            )
            ax.set_xlim(-1, max(max_commits - 1, 5))
            ax.set_ylim(-0.5, len(resolved_branches) - 0.5)
            ax.set_yticks(range(len(resolved_branches)))
            ax.set_yticklabels([b["name"] for b in reversed(resolved_branches)])

            legend_patches = [
                mpatches.Patch(color=self.colors[key], label=key.capitalize())
                for key in ["main", "develop", "feature", "hotfix"]
                if any(key in str(b["name"]).lower() for b in resolved_branches)
            ]
            if legend_patches:
                ax.legend(handles=legend_patches, loc="upper right")

            if sample:
                _annotate_sample_figure(fig)
                fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.93))
            else:
                fig.tight_layout()

            if output_path:
                metadata = {
                    "Title": effective_title,
                    "Description": (
                        _SAMPLE_BANNER_TEXT
                        if sample
                        else f"Git tree chart ({data_source} data)"
                    ),
                    "Source": data_source,
                    "SampleData": "true" if sample else "false",
                }
                _save_chart_figure(fig, output_path, metadata=metadata)
            if show_plot:
                plt.show()
            else:
                plt.close(fig)
                fig = None

            logger.info(
                "Git tree PNG visualization '%s' generated successfully",
                effective_title,
            )
            return True

        except Exception as e:
            if fig is not None:
                plt.close(fig)
            logger.error(
                "Error creating Git tree PNG visualization: %s", e, exc_info=True
            )
            return False

    def visualize_git_tree_mermaid(
        self,
        repository_path: str | None = None,
        branches: list[dict[str, Any]] | None = None,
        commits: list[dict[str, Any]] | None = None,
        title: str = "Git Tree Diagram",
        output_path: str | None = None,
    ) -> str:
        """Create a Mermaid Git tree/branch diagram."""
        logger.debug("Creating Git tree Mermaid diagram: %s", title)

        try:
            if repository_path and _GIT_OPS:
                if not is_git_repository(repository_path):
                    logger.error("Path %s is not a Git repository", repository_path)
                    return ""

                commits_data = get_commit_history(20, repository_path)
                current_branch = get_current_branch(repository_path)

                branches = [
                    {"name": current_branch or "main", "created_at": "2024-01-01"}
                ]
                commits = [
                    {
                        "hash": commit["hash"],
                        "message": commit["message"],
                        "branch": current_branch or "main",
                        "date": commit["date"],
                    }
                    for commit in commits_data
                ]

            mermaid_content = self.mermaid_generator.create_git_branch_diagram(
                branches=branches, commits=commits, title=title, output_path=output_path
            )

            logger.info("Git tree Mermaid diagram '%s' generated successfully", title)
            return mermaid_content

        except Exception as e:
            logger.error(
                "Error creating Git tree Mermaid diagram: %s", e, exc_info=True
            )
            return ""

    def visualize_commit_activity_png(
        self,
        repository_path: str | os.PathLike[str] | None = None,
        commits: list[dict[str, Any]] | None = None,
        title: str = "Commit Activity",
        output_path: str | os.PathLike[str] | None = None,
        show_plot: bool = False,
        figure_size: tuple[int, int] = (12, 6),
        days_back: int = 30,
        *,
        sample: bool = False,
    ) -> bool:
        """Create a PNG chart showing commit activity over time.

        Requires either ``repository_path``, a non-empty ``commits`` list, or
        ``sample=True`` (never combined with real inputs). Empty, invalid,
        absent, or inaccessible inputs return ``False`` without emitting a file.
        """
        logger.debug("Creating commit activity PNG chart: %s", title)

        if isinstance(days_back, bool) or days_back <= 0:
            logger.error("days_back must be positive, got %s", days_back)
            return False
        if not isinstance(sample, bool):
            logger.error("sample must be a bool, got %r", sample)
            return False

        has_repo = repository_path is not None
        has_commits = commits is not None

        if sample:
            if has_repo or has_commits:
                logger.error(
                    "Ambiguous inputs: sample=True cannot be combined with "
                    "repository_path or commits"
                )
                return False
        else:
            if has_repo and has_commits:
                logger.error(
                    "Ambiguous inputs: repository_path cannot be combined with "
                    "explicit commits"
                )
                return False
            if not has_repo and not has_commits:
                logger.warning(
                    "No repository_path or explicit commits provided; "
                    "pass sample=True for synthetic sample data"
                )
                return False

        fig = None
        try:
            if sample:
                resolved_commits = self._generate_sample_commits(days_back)
                effective_title = _format_sample_title(title)
                data_source = "sample"
            elif has_repo:
                assert repository_path is not None
                valid_repo = _validate_repository_path(repository_path)
                if valid_repo is None:
                    return False

                resolved_commits = get_commit_history(100, valid_repo)
                if not resolved_commits:
                    logger.warning("Repository %s has no commit history", valid_repo)
                    return False
                effective_title = title
                data_source = "repository"
            else:
                if not isinstance(commits, list) or not commits:
                    logger.warning(
                        "A non-empty commits list is required for commit activity PNG"
                    )
                    return False
                if any(not isinstance(commit, dict) for commit in commits):
                    logger.error("Invalid commit entries provided for activity PNG")
                    return False
                resolved_commits = commits
                effective_title = title
                data_source = "explicit"

            commit_dates = []
            for commit in resolved_commits:
                date = _parse_commit_date(commit.get("date", ""))
                if date is not None:
                    commit_dates.append(date.date())

            if not commit_dates:
                logger.warning("No valid commit dates found")
                return False

            commit_counts = Counter(commit_dates)

            end_date = max(commit_dates)
            start_date = end_date - timedelta(days=days_back)
            date_range = [start_date + timedelta(days=i) for i in range(days_back + 1)]
            daily_counts = [commit_counts.get(date, 0) for date in date_range]

            fig, ax = plt.subplots(figsize=figure_size)

            ax.bar(date_range, daily_counts, color=self.colors["commit"], alpha=0.7)
            ax.set_xlabel("Date")
            ax.set_ylabel("Number of Commits")
            ax.set_title(effective_title)

            ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
            ax.xaxis.set_major_locator(
                mdates.DayLocator(interval=max(1, days_back // 10))
            )
            plt.xticks(rotation=45)

            total_commits = sum(daily_counts)
            avg_commits = total_commits / days_back
            ax.text(
                0.02,
                0.95,
                f"Total: {total_commits} commits\nAvg: {avg_commits:.1f} commits/day",
                transform=ax.transAxes,
                va="top",
                bbox={"boxstyle": "round", "facecolor": "white", "alpha": 0.8},
            )

            if sample:
                _annotate_sample_figure(fig)
                fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.93))
            else:
                fig.tight_layout()

            if output_path:
                metadata = {
                    "Title": effective_title,
                    "Description": (
                        _SAMPLE_BANNER_TEXT
                        if sample
                        else f"Commit activity chart ({data_source} data)"
                    ),
                    "Source": data_source,
                    "SampleData": "true" if sample else "false",
                }
                _save_chart_figure(fig, output_path, metadata=metadata)
            if show_plot:
                plt.show()
            else:
                plt.close(fig)
                fig = None

            logger.info(
                "Commit activity PNG chart '%s' generated successfully",
                effective_title,
            )
            return True

        except Exception as e:
            if fig is not None:
                plt.close(fig)
            logger.error(
                "Error creating commit activity PNG chart: %s", e, exc_info=True
            )
            return False
