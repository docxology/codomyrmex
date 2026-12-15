import json
import sys
from pathlib import Path

import yaml

from codomyrmex.cli.utils import print_error, print_success
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


def _print_missing_upstream_hint(upstream_dir: Path) -> None:
    if not upstream_dir.is_dir():
        print(
            f"No local upstream checkout at {upstream_dir}. "
            "Run `codomyrmex skills sync` to fetch upstream skills.",
            file=sys.stderr,
        )


def handle_skills_sync(force: bool) -> bool:
    """Handle skills sync command."""
    try:
        from codomyrmex.skills import get_skills_manager

        manager = get_skills_manager()

        print("Syncing skills with upstream repository...")
        success = manager.sync_upstream(force=force)

        if success:
            print_success("Skills synced successfully")
        else:
            print_error("Failed to sync skills")
        return success
    except Exception as e:
        logger.error("Error syncing skills: %s", e, exc_info=True)
        print_error(f"Error syncing skills: {e!s}")
        return False


def handle_skills_list(category: str | None) -> bool:
    """Handle skills list command."""
    try:
        from codomyrmex.skills import get_skills_manager

        manager = get_skills_manager()
        skills = manager.list_skills(category=category)

        if not skills:
            print(
                "No skills found" + (f" in category '{category}'" if category else "")
            )
            _print_missing_upstream_hint(manager.upstream_dir)
            return True

        print(f"Found {len(skills)} skill(s):\n")
        for skill in skills:
            cat = skill["category"]
            name = skill["name"]
            source = skill.get("metadata", {}).get("source", "unknown")
            print(f"  {cat}/{name} ({source})")

        return True
    except Exception as e:
        logger.error("Error listing skills: %s", e, exc_info=True)
        print_error(f"Error listing skills: {e!s}")
        return False


def handle_skills_get(category: str, name: str, output: str | None) -> bool:
    """Handle skills get command."""
    try:
        from codomyrmex.skills import get_skills_manager

        manager = get_skills_manager()
        skill = manager.get_skill(category, name)

        if skill is None:
            print_error(f"Skill not found: {category}/{name}")
            _print_missing_upstream_hint(manager.upstream_dir)
            return False

        if output:
            output_path = Path(output)
            if output_path.suffix in [".yaml", ".yml"]:
                with open(output_path, "w", encoding="utf-8") as f:
                    yaml.dump(skill, f, default_flow_style=False, sort_keys=False)
            else:
                with open(output_path, "w", encoding="utf-8") as f:
                    json.dump(skill, f, indent=2, ensure_ascii=False)
            print_success(f"Skill saved to {output}")
        else:
            print(json.dumps(skill, indent=2, default=str, ensure_ascii=False))

        return True
    except Exception as e:
        logger.error("Error getting skill: %s", e, exc_info=True)
        print_error(f"Error getting skill: {e!s}")
        return False


def handle_skills_search(query: str) -> bool:
    """Handle skills search command."""
    try:
        from codomyrmex.skills import get_skills_manager

        manager = get_skills_manager()
        results = manager.search_skills(query)

        if not results:
            print(f"No skills found matching '{query}'")
            _print_missing_upstream_hint(manager.upstream_dir)
            return True

        print(f"Found {len(results)} matching skill(s):\n")
        for result in results:
            cat = result["category"]
            name = result["name"]
            source = result.get("metadata", {}).get("source", "unknown")
            print(f"  {cat}/{name} ({source})")

        return True
    except Exception as e:
        logger.error("Error searching skills: %s", e, exc_info=True)
        print_error(f"Error searching skills: {e!s}")
        return False
