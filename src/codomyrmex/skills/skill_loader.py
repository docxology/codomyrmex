"""Skill Loader Module

Handles loading and parsing YAML skill files with merge logic.
"""

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

try:
    from codomyrmex.logging_monitoring import get_logger

    logger = get_logger(__name__)
except ImportError:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)


class SkillLoader:
    """Loads and parses YAML skill files with merge logic."""

    def __init__(
        self, upstream_dir: Path, custom_dir: Path, cache_dir: Path | None = None
    ):
        """
        Initialize SkillLoader.

        Args:
            upstream_dir: Directory containing upstream skills
            custom_dir: Directory containing custom skills
            cache_dir: Directory for caching merged skills (optional)
        """
        self.upstream_dir = Path(upstream_dir)
        self.custom_dir = Path(custom_dir)
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self._cache: dict[str, dict[str, Any]] = {}

        logger.info(
            "SkillLoader initialized: upstream=%s, custom=%s, cache=%s",
            upstream_dir,
            custom_dir,
            cache_dir,
        )

    def load_skill_file(self, path: Path) -> dict[str, Any] | None:
        """
        Load a skill file from disk.

        Args:
            path: Path to the skill YAML file

        Returns:
            Parsed skill data or None if file doesn't exist or is invalid
        """
        if yaml is None:
            logger.error("PyYAML not installed. Install with: uv pip install pyyaml")
            return None

        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except FileNotFoundError:
            logger.debug("Skill file does not exist: %s", path)
        except (
            AttributeError,
            IndexError,
            KeyError,
            OSError,
            ValueError,
            yaml.YAMLError,
        ) as e:
            # Explicit scalar tags can raise built-in exceptions; their messages can
            # include excerpts from the file.
            logger.error("Error loading skill file %s (%s)", path, type(e).__name__)
        else:
            if isinstance(data, dict):
                return data
            logger.warning("Skill file does not contain a dictionary: %s", path)
        return None

    @staticmethod
    def _find_skill_file(category_dir: Path, name: str) -> Path | None:
        nested = category_dir / name / "skill.yaml"
        if nested.is_file():
            return nested
        flat = category_dir / f"{name}.yaml"
        return flat if flat.is_file() else None

    @staticmethod
    def _set_source(
        skill: dict[str, Any], source: str, *, upstream_available: bool = False
    ) -> None:
        """Set loader-owned provenance on a freshly parsed skill."""
        skill["_source"] = source
        if upstream_available:
            skill["_upstream_available"] = True
        else:
            skill.pop("_upstream_available", None)

    def get_skill_paths(
        self, category: str, name: str
    ) -> tuple[Path | None, Path | None]:
        """
        Get paths for upstream and custom skill files.

        Args:
            category: Skill category
            name: Skill name

        Returns:
            tuple of (upstream_path, custom_path)
        """
        return (
            self._find_skill_file(self.upstream_dir / category, name),
            self._find_skill_file(self.custom_dir / category, name),
        )

    def get_merged_skill(self, category: str, name: str) -> dict[str, Any] | None:
        """
        Get a skill with custom overrides applied.

        Args:
            category: Skill category
            name: Skill name

        Returns:
            Merged skill data or None if skill doesn't exist
        """
        cache_key = f"{category}/{name}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        upstream_path, custom_path = self.get_skill_paths(category, name)

        upstream_skill = self.load_skill_file(upstream_path) if upstream_path else None
        custom_skill = self.load_skill_file(custom_path) if custom_path else None

        # An empty custom mapping is still an override.
        if custom_skill is not None:
            merged = custom_skill
            self._set_source(
                merged, "custom", upstream_available=upstream_skill is not None
            )
        elif upstream_skill is not None:
            merged = upstream_skill
            self._set_source(merged, "upstream")
        else:
            logger.debug("Skill not found: %s/%s", category, name)
            return None

        # Cache the result
        self._cache[cache_key] = merged

        # Optionally save to cache directory
        if self.cache_dir and yaml is not None:
            cache_file = self.cache_dir / f"{category}_{name}.yaml"
            try:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                with open(cache_file, "w", encoding="utf-8") as f:
                    yaml.dump(merged, f, default_flow_style=False)
            except Exception as e:
                logger.warning("Failed to cache skill: %s", e)

        return merged

    @staticmethod
    def _iter_skill_paths(root: Path) -> Iterator[tuple[str, dict[str, Path]]]:
        if not root.is_dir():
            return
        for category_dir in root.iterdir():
            if not category_dir.is_dir():
                continue
            paths: dict[str, Path] = {}
            for item in category_dir.iterdir():
                if item.is_dir():
                    nested = item / "skill.yaml"
                    if nested.is_file():
                        paths[item.name] = nested
                elif item.suffix == ".yaml" and item.is_file():
                    # Match the direct lookup's nested-before-flat precedence.
                    paths.setdefault(item.stem, item)
            yield category_dir.name, paths

    def load_all_skills(self) -> dict[str, dict[str, dict[str, Any]]]:
        """
        Load local skills with custom overrides and provenance applied.

        Returns:
            Dictionary mapping category -> name -> skill_data
        """
        all_skills: dict[str, dict[str, dict[str, Any]]] = {}
        sources = (("upstream", self.upstream_dir), ("custom", self.custom_dir))
        for source, root in sources:
            for category, paths in self._iter_skill_paths(root):
                if category not in all_skills:
                    all_skills[category] = {}
                skills = all_skills[category]
                for name, path in paths.items():
                    data = self.load_skill_file(path)
                    if data is not None:
                        self._set_source(
                            data, source, upstream_available=name in skills
                        )
                        skills[name] = data
        return all_skills

    def merge_skills(
        self, upstream: dict[str, Any], custom: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Merge upstream and custom skills (custom overrides upstream).

        Args:
            upstream: Upstream skill data
            custom: Custom skill data

        Returns:
            Merged skill data
        """
        merged = upstream.copy()
        merged.update(custom)
        merged["_source"] = "merged"
        merged["_upstream_available"] = True
        merged["_custom_available"] = True
        return merged

    def clear_cache(self) -> None:
        """Clear the skill cache."""
        self._cache.clear()
        logger.debug("Skill cache cleared")
