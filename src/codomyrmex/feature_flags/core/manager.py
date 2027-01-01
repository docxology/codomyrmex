"""Feature manager — thin orchestrator for feature flags and rollouts.

This module integrates evaluation logic, storage backends, and rollout management.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from codomyrmex.feature_flags.evaluation import (
    FlagDefinition,
    FlagEvaluator,
    TargetingRule,
)
from codomyrmex.feature_flags.rollout import RolloutManager
from codomyrmex.feature_flags.storage import FlagStore, InMemoryFlagStore
from codomyrmex.feature_flags.strategies import EvaluationContext
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


class FeatureManager:
    """Manages feature flags by orchestrating evaluation, storage, and rollouts.

    Example::

        fm = FeatureManager()
        fm.create_flag("dark_mode", enabled=True)
        fm.create_flag("new_checkout", percentage=25.0)

        if fm.is_enabled("dark_mode"):
            # ...
    """

    def __init__(
        self,
        storage: FlagStore | None = None,
        evaluator: FlagEvaluator | None = None,
        rollout_manager: RolloutManager | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self._storage = storage or InMemoryFlagStore()
        self._evaluator = evaluator or FlagEvaluator()
        self._rollout_manager = rollout_manager or RolloutManager()
        self._overrides: dict[str, bool] = {}

        if config:
            self._bootstrap_config(config)

    def _bootstrap_config(self, config: dict[str, Any]) -> None:
        """Bootstrap flags from a configuration dictionary."""
        for key, val in config.items():
            if isinstance(val, bool):
                self.create_flag(key, enabled=val)
            elif isinstance(val, dict):
                self.create_flag(key, **val)
            else:
                # Multivariate value
                self.create_flag(key, enabled=True, metadata={"value": val})

    # ── Flag Lifecycle ──────────────────────────────────────────────

    def create_flag(
        self,
        name: str,
        enabled: bool = True,
        percentage: float = 100.0,
        targeting_rules: list[TargetingRule] | None = None,
        metadata: dict[str, Any] | None = None,
        description: str = "",
        **kwargs: Any,
    ) -> FlagDefinition:
        """Create or update a flag definition."""
        # JSON configuration supplies dictionaries. Do not append shortcuts to
        # a caller's rule list.
        rules = [
            TargetingRule(**rule) if isinstance(rule, dict) else rule
            for rule in targeting_rules or []
        ]
        if "allowlist" in kwargs:
            rules.append(TargetingRule("user_id", "in", kwargs["allowlist"]))
        if "denylist" in kwargs:
            rules.append(TargetingRule("user_id", "not_in", kwargs["denylist"]))

        flag = FlagDefinition(
            name=name,
            enabled=enabled,
            percentage=percentage,
            targeting_rules=rules,
            description=description,
            metadata=metadata or {},
        )
        # Keep in-memory metadata and rule values intact. Only the rule
        # records themselves need converting for JSON-backed stores.
        data = vars(flag).copy()
        data["targeting_rules"] = [vars(rule).copy() for rule in rules]
        self._storage.set(name, data)
        logger.info("Flag created/updated: %s", name)
        return flag

    def delete_flag(self, name: str) -> bool:
        """Remove a flag definition."""
        return self._storage.delete(name)

    def get_flag(self, name: str) -> FlagDefinition | None:
        """Get the full flag definition."""
        data = self._storage.get(name)
        if data:
            # Reconstruct FlagDefinition
            # Note: targeting_rules need special handling if they are dicts
            rules_data = data.get("targeting_rules", [])
            rules = [
                TargetingRule(**r) if isinstance(r, dict) else r for r in rules_data
            ]
            return FlagDefinition(
                name=data["name"],
                enabled=data["enabled"],
                percentage=data["percentage"],
                targeting_rules=rules,
                description=data.get("description", ""),
                metadata=data.get("metadata", {}),
            )
        return None

    def list_flags(self) -> list[FlagDefinition]:
        """list all registered flags."""
        return [self.get_flag(name) for name in self._storage.list_all()]  # type: ignore

    # ── Evaluation ──────────────────────────────────────────────────

    def is_enabled(
        self, name: str, default: bool = False, **context_attrs: Any
    ) -> bool:
        """Evaluate whether a flag is enabled for the given context."""
        if name in self._overrides:
            return self._overrides[name]

        flag = self.get_flag(name)
        if flag is None:
            return default

        user_id = context_attrs.pop("user_id", None)
        session_id = context_attrs.pop("session_id", None)
        environment = context_attrs.pop("environment", "production")

        context = EvaluationContext(
            user_id=user_id,
            session_id=session_id,
            environment=environment,
            attributes=context_attrs,
        )

        result = self._evaluator.evaluate(flag, context)
        return result.enabled

    def get_value(self, name: str, default: Any = None, **context_attrs: Any) -> Any:
        """Get a multivariate flag value."""
        flag = self.get_flag(name)
        if flag is None:
            return default

        # If enabled, return the value from metadata
        if self.is_enabled(name, **context_attrs):
            return flag.metadata.get("value", default)
        return default

    # ── Overrides ───────────────────────────────────────────────────

    def set_override(self, name: str, enabled: bool) -> None:
        """set a runtime override for a flag."""
        self._overrides[name] = enabled

    def clear_override(self, name: str) -> None:
        """Clear a runtime override."""
        self._overrides.pop(name, None)

    # ── Persistence ─────────────────────────────────────────────────

    def load_from_file(self, file_path: str) -> int:
        """Load flags from a JSON file."""
        path = Path(file_path)
        if not path.exists():
            return 0

        with open(path) as f:
            data = json.load(f)
            self._bootstrap_config(data)
            return len(data)

    def save_to_file(self, file_path: str) -> None:
        """Save all flags to a JSON file."""
        flags_data = {}
        for flag in self.list_flags():
            flags_data[flag.name] = {
                "enabled": flag.enabled,
                "percentage": flag.percentage,
                "description": flag.description,
                "metadata": flag.metadata,
                "targeting_rules": [vars(rule) for rule in flag.targeting_rules],
            }

        with open(file_path, "w") as f:
            json.dump(flags_data, f, indent=2)

    # ── Summary ─────────────────────────────────────────────────────

    def summary(self) -> dict[str, Any]:
        """Return a summary of the managed flags."""
        all_flags = self.list_flags()
        return {
            "total_flags": len(all_flags),
            "enabled_globally": sum(1 for f in all_flags if f.enabled),
            "with_rollout": sum(1 for f in all_flags if f.percentage < 100.0),
            "with_rules": sum(1 for f in all_flags if f.targeting_rules),
            "overrides": len(self._overrides),
        }
