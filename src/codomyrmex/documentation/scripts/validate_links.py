import re
import sys
from pathlib import Path

from codomyrmex.documentation.scripts._audit_files import discover_markdown
from codomyrmex.logging_monitoring import get_logger

"""
Validate all internal links in README.md and AGENTS.md files.
"""


logger = get_logger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[4]


def find_markdown_links(content: str) -> list[tuple[str, str]]:
    """Find all markdown links in content."""
    # Pattern: [text](path)
    pattern = r"\[([^\]]+)\]\(([^)]+)\)"
    return re.findall(pattern, content)


def resolve_link(base_path: Path, link: str) -> Path | None:
    """Resolve a relative link to an absolute path."""
    # Remove anchors
    link = link.split("#", maxsplit=1)[0]

    if not link:
        return None

    # Absolute links (starting with /)
    if link.startswith("/"):
        return REPO_ROOT / link.lstrip("/")

    # Relative links
    base_dir = base_path.parent if base_path.is_file() else base_path

    # Handle parent directory references
    resolved = (base_dir / link).resolve()

    # Check if within repo
    try:
        resolved.relative_to(REPO_ROOT)
        return resolved
    except ValueError as e:
        logger.warning("Failed to resolve link %s: %s", link, e)
        return None


def validate_file(filepath: Path) -> list[tuple[str, str]]:
    """Validate links in a file."""
    content = filepath.read_text(encoding="utf-8")
    links = find_markdown_links(content)

    broken = []
    for text, link in links:
        # Same-page fragments require no filesystem lookup.
        if link.startswith(("http://", "https://", "mailto:", "#")):
            continue

        resolved = resolve_link(filepath, link)
        if resolved is None or not resolved.exists():
            broken.append((link, text))

    return broken


def main() -> int:
    """Validate all documentation files."""
    errors: list[str] = []
    all_files = discover_markdown(REPO_ROOT, navigation=True, errors=errors)

    total_broken = 0
    files_with_issues = []

    for filepath in all_files:
        try:
            broken = validate_file(filepath)
        except (OSError, UnicodeError):
            errors.append(filepath.relative_to(REPO_ROOT).as_posix())
            continue
        if broken:
            total_broken += len(broken)
            files_with_issues.append((filepath.relative_to(REPO_ROOT), broken))

    for path in sorted(errors):
        print(f"Incomplete scan: cannot read {path}", file=sys.stderr)
    if files_with_issues:
        print(f"Found {total_broken} broken links in {len(files_with_issues)} files:\n")
        for filepath, broken in files_with_issues[:20]:  # Show first 20
            print(f"{filepath}:")
            for link, text in broken:
                print(f"  - [{text}]({link})")
        if len(files_with_issues) > 20:
            print(f"\n... and {len(files_with_issues) - 20} more files")
    elif not errors:
        print("All links validated successfully!")
    return 1 if errors or total_broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
