"""MCP tool definitions for the agentic_memory module.

Exposes memory CRUD and search as MCP tools discoverable by
Claude Code and other MCP-compatible agents.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from codomyrmex.logging_monitoring import get_logger
from codomyrmex.model_context_protocol.decorators import mcp_tool

if TYPE_CHECKING:
    from codomyrmex.agentic_memory.core.memory import AgentMemory

logger = get_logger(__name__)


def _agent_memory() -> AgentMemory:
    """Use the same persistent store across separate tool calls."""
    from codomyrmex.agentic_memory.core.memory import AgentMemory
    from codomyrmex.agentic_memory.core.sqlite_store import SQLiteStore

    return AgentMemory(SQLiteStore("memory.db"))


def _vector_memory() -> type:
    """Lazy import VectorStoreMemory to avoid circular imports.

    Returns:
        The VectorStoreMemory class (not an instance).
    """
    from codomyrmex.agentic_memory.core.memory import VectorStoreMemory

    return VectorStoreMemory


@mcp_tool(
    category="agentic_memory",
    description="Store a new memory entry with content, optional type, and importance.",
)
def memory_put(
    content: str,
    memory_type: str = "episodic",
    importance: str = "medium",
) -> dict[str, Any]:
    """Save a memory. Returns the created memory as a dict."""
    from codomyrmex.agentic_memory.core.models import MemoryImportance, MemoryType

    if not content or not content.strip():
        raise ValueError("content must be a non-empty string")

    valid_types = {e.value for e in MemoryType}
    if memory_type not in valid_types:
        raise ValueError(
            f"memory_type must be one of {sorted(valid_types)!r}, got {memory_type!r}"
        )

    valid_importance = {e.name.lower() for e in MemoryImportance}
    if importance.lower() not in valid_importance:
        raise ValueError(
            f"importance must be one of {sorted(valid_importance)!r}, got {importance!r}"
        )

    agent = _agent_memory()
    mem = agent.remember(
        content,
        memory_type=MemoryType(memory_type),
        importance=MemoryImportance[importance.upper()],
    )
    return mem.to_dict()


@mcp_tool(
    category="agentic_memory",
    description="Retrieve a memory by its ID.",
)
def memory_get(memory_id: str) -> dict[str, Any] | None:
    """Fetch a single memory. Returns None if not found."""
    if not memory_id or not memory_id.strip():
        raise ValueError("memory_id must be a non-empty string")
    agent = _agent_memory()
    mem = agent.store.get(memory_id)
    return mem.to_dict() if hasattr(mem, "to_dict") else mem


def _format_results(results: list) -> list[dict[str, Any]]:
    """Format raw VectorStoreMemory search results into dicts."""
    return [
        {
            "memory": r.memory.to_dict(),
            "relevance": r.relevance_score,
            "combined_score": r.combined_score,
        }
        for r in results
    ]


def _inject_rules(context_rules: str, formatted: list[dict[str, Any]]) -> None:
    """Prepend applicable rule-engine entries to *formatted* in-place."""
    try:
        from codomyrmex.agentic_memory.rules.engine import RuleEngine

        engine = RuleEngine()
        file_path = (
            context_rules if "." in context_rules or "/" in context_rules else None
        )
        module_name = context_rules if not file_path else None
        rule_set = engine.get_applicable_rules(
            file_path=file_path, module_name=module_name
        )
        for rule in reversed(list(rule_set.resolved())):
            formatted.insert(
                0,
                {
                    "memory": {
                        "id": f"rule-{rule.name}",
                        "content": rule.raw_content,
                        "memory_type": "semantic",
                        "importance": 4,
                        "metadata": {
                            "source": "rule_engine",
                            "priority": rule.priority.name,
                            "rule_name": rule.name,
                        },
                        "tags": ["rule", rule.priority.name.lower()],
                    },
                    "relevance": 1.0,
                    "combined_score": 1.0,
                },
            )
    except Exception:
        logger.warning("Rule injection failed during memory_search", exc_info=True)


@mcp_tool(
    category="agentic_memory",
    description="Search across stored memories using semantic similarity. Returns top-k results.",
)
def memory_search(
    query: str,
    k: int = 5,
    context_rules: str = "",
) -> list[dict[str, Any]]:
    """Search stored memories. Optionally prepends context rules if *context_rules* is given."""
    memory = _vector_memory()()
    formatted = _format_results(memory.search(query, k=k))
    if context_rules:
        _inject_rules(context_rules, formatted)
    return formatted


@mcp_tool(
    category="agentic_memory",
    description="Synchronize an Obsidian vault with agentic memory.",
)
def obsidian_sync(vault_path: str, export_folder: str = "Memories") -> dict[str, Any]:
    """Sync Obsidian vault.

    Args:
        vault_path: Absolute path to the Obsidian vault.
        export_folder: Path within the vault for exported memories.
    """
    from codomyrmex.agentic_memory.obsidian.vault import ObsidianVault
    from codomyrmex.agentic_memory.obsidian_bridge import ObsidianMemoryBridge

    vault = ObsidianVault(vault_path)
    memory = _vector_memory()()
    bridge = ObsidianMemoryBridge(vault, memory, export_folder=export_folder)

    return bridge.sync()
