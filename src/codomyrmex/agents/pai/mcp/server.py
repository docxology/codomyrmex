"""MCP server setup and execution."""

import json
import threading
import time
from copy import deepcopy
from typing import Any

from codomyrmex.logging_monitoring import get_logger
from codomyrmex.model_context_protocol.tool_annotations import annotated_tool_schema
from codomyrmex.model_context_protocol.tool_tagging import manifest_tags

from .definitions import PROMPT_DEFINITIONS, RESOURCE_DEFINITIONS, TOOL_DEFINITIONS
from .discovery import discover_dynamic_tools
from .path_policy import guard_tool_arguments
from .proxy_tools import get_package_version, tool_pai_status

logger = get_logger(__name__)

_REGISTRY_CACHE: "_ToolRegistry | None" = None
_REGISTRY_EXPIRY: float = 0.0
_REGISTRY_LOCK = threading.RLock()


class _ToolRegistry:
    """Lightweight in-process tool registry (replaces MCPToolRegistry from mcp SDK)."""

    def __init__(self) -> None:
        self._tools: dict[str, dict[str, Any]] = {}

    def register(self, *, tool_name: str, schema: dict[str, Any], handler: Any) -> None:
        schema = annotated_tool_schema(schema, handler)
        existing = self._tools.get(tool_name)
        if existing is not None:
            # Static definitions are the compatibility contract. Dynamic
            # discovery must not silently replace one with a same-named,
            # potentially different handler.
            if existing["schema"] != schema or existing["handler"] is not handler:
                logger.warning(
                    "Ignoring duplicate MCP tool %s from %s; first registration wins",
                    tool_name,
                    getattr(handler, "__module__", type(handler).__name__),
                )
            return
        self._tools[tool_name] = {
            "schema": deepcopy(schema),
            "handler": handler,
            "name": tool_name,
        }

    def list_tools(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> dict[str, Any] | None:
        tool = self._tools.get(name)
        if tool is None:
            return None
        result = dict(tool)
        result["schema"] = deepcopy(tool["schema"])
        return result


def _build_registry() -> "_ToolRegistry":
    """Construct a fresh registry from static + dynamic tools."""
    registry = _ToolRegistry()
    for name, description, handler, input_schema in TOOL_DEFINITIONS:
        registry.register(
            tool_name=name,
            schema={
                "name": name,
                "description": description,
                "inputSchema": input_schema,
            },
            handler=handler,
        )
    for name, description, handler, input_schema in discover_dynamic_tools():
        registry.register(
            tool_name=name,
            schema={
                "name": name,
                "description": description,
                "inputSchema": input_schema,
            },
            handler=handler,
        )
    return registry


def get_tool_registry(ttl: float = 300.0) -> "_ToolRegistry":
    """Return the tool registry, rebuilding it at most once per *ttl* seconds.

    Args:
        ttl: Cache lifetime in seconds (matches the dynamic tool discovery TTL).

    Returns:
        A :class:`_ToolRegistry` with core static tools + dynamically discovered module tools.
    """
    global _REGISTRY_CACHE, _REGISTRY_EXPIRY
    now = time.monotonic()
    if _REGISTRY_CACHE is not None and now < _REGISTRY_EXPIRY:
        return _REGISTRY_CACHE
    with _REGISTRY_LOCK:
        # Double-checked locking
        now = time.monotonic()
        if _REGISTRY_CACHE is not None and now < _REGISTRY_EXPIRY:
            return _REGISTRY_CACHE
        _REGISTRY_CACHE = _build_registry()
        _REGISTRY_EXPIRY = now + ttl
        return _REGISTRY_CACHE


def invalidate_tool_registry() -> None:
    """Force the next :func:`get_tool_registry` call to rebuild the registry."""
    global _REGISTRY_CACHE, _REGISTRY_EXPIRY
    with _REGISTRY_LOCK:
        _REGISTRY_CACHE = None
        _REGISTRY_EXPIRY = 0.0


def _modules_provider() -> str:
    """Provide JSON list of all Codomyrmex modules."""
    import codomyrmex

    return json.dumps({"modules": codomyrmex.list_modules()})


def _status_provider() -> str:
    """Provide JSON PAI status."""
    return json.dumps(tool_pai_status())


def create_codomyrmex_mcp_server(
    *,
    name: str = "codomyrmex-mcp-server",
    transport: str = "stdio",
):
    """Create a fully-configured MCP server with all Codomyrmex capabilities.

    Args:
        name: Server identity name.
        transport: ``"stdio"`` or ``"http"``.

    Returns:
        An MCPServer ready to ``run()``.
    """
    from codomyrmex.model_context_protocol.transport.server import (
        MCPServer,
        MCPServerConfig,
    )

    config = MCPServerConfig(name=name, transport=transport)
    server = MCPServer(config=config)

    # ── Warm-up: eagerly populate discovery cache ─────────────────
    if config.warm_up:
        t0 = time.monotonic()
        discover_dynamic_tools()
        warm_ms = (time.monotonic() - t0) * 1000
        logger.info("Discovery warm-up completed in %.0fms", warm_ms)

    # ── Register tools (Static + Dynamic) ──────────────────────────
    registry = get_tool_registry()
    # The server uses its own internal registry, so we copy over
    # (or ideally server accepts a pre-built registry, but standard pattern confirms manual reg)

    from codomyrmex.agents.pai.trust_gateway import SecurityError, trusted_call_tool

    def _wrap_with_trust(tool_name: str, handler: Any) -> Any:
        """Wrap a raw handler to enforce trust level before execution.

        MCP protocol callers go through this wrapper; the direct Python
        API already routes through ``trusted_call_tool()``.
        """

        def _trusted_handler(**kwargs: Any) -> dict[str, Any]:
            try:
                guarded_kwargs = guard_tool_arguments(tool_name, kwargs)
                return trusted_call_tool(tool_name, **guarded_kwargs)
            except SecurityError as exc:
                raise
            except Exception as exc:
                return {"error": str(exc), "status": "error"}

        return _trusted_handler

    for tool_name in registry.list_tools():
        tool = registry.get(tool_name)
        if tool:
            server.register_tool(
                name=tool_name,
                schema=tool["schema"],
                handler=_wrap_with_trust(tool_name, tool["handler"]),
            )

    # ── Register resources ────────────────────────────────────────
    for uri, res_name, res_desc, mime in RESOURCE_DEFINITIONS:
        if uri == "codomyrmex://modules":
            provider = _modules_provider
        elif uri == "codomyrmex://status":
            provider = _status_provider
        else:
            provider = None

        server.register_resource(
            uri=uri,
            name=res_name,
            description=res_desc,
            mime_type=mime,
            content_provider=provider,
        )

    # ── Register prompts ──────────────────────────────────────────
    for prompt_name, prompt_desc, prompt_args, template in PROMPT_DEFINITIONS:
        server.register_prompt(
            name=prompt_name,
            description=prompt_desc,
            arguments=prompt_args,
            template=template,
        )

    # ── Register discovery metrics resource ────────────────────────
    def _discovery_metrics_provider() -> str:
        from codomyrmex.agents.pai.mcp.discovery import get_discovery_metrics

        metrics = get_discovery_metrics()
        if metrics is None:
            return json.dumps({"error": "Discovery engine not yet initialized"})
        last_scan = metrics.get("last_scan_time")
        return json.dumps(
            {
                "total_tools": metrics.get("total_tools", 0),
                "scan_duration_ms": metrics.get("scan_duration_ms", 0.0),
                "failed_modules": metrics.get("failed_modules", []),
                "modules_scanned": metrics.get("modules_scanned", 0),
                "cache_hits": metrics.get("cache_hits", 0),
                "last_scan_time": last_scan.isoformat() if last_scan else None,
            }
        )

    server.register_resource(
        uri="codomyrmex://discovery/metrics",
        name="Discovery Metrics",
        description="Runtime metrics from MCP tool discovery (scan time, failures, cache hits).",
        mime_type="application/json",
        content_provider=_discovery_metrics_provider,
    )

    logger.info(
        "Codomyrmex MCP server created: %d tools, %d resources, %d prompts",
        server.tool_count,
        server.resource_count,
        server.prompt_count,
    )
    return server


def call_tool(name: str, **kwargs: Any) -> dict[str, Any]:
    """Call a Codomyrmex MCP tool directly (no MCP protocol overhead).

    This is the fastest way to invoke tools from Python code.
    Supports both static core tools and dynamically discovered module tools.

    Delegates to ``trust_gateway.trusted_call_tool`` to ensure:
    1. Authorization policies are enforced.
    2. Audit logs are recorded.
    3. Destructive actions are confirmed.

    Args:
        name: Tool name (e.g. ``"codomyrmex.list_modules"``).
        **kwargs: Tool arguments.

    Returns:
        Tool result dictionary.  On error, returns a dict with
        ``"error"`` key containing a structured :class:`MCPToolError` dict.

    Raises:
        KeyError: If the tool name is not registered.
    """
    from codomyrmex.agents.pai.trust_gateway import SecurityError, trusted_call_tool
    from codomyrmex.logging_monitoring.core.correlation import with_correlation
    from codomyrmex.model_context_protocol.errors import (
        MCPErrorCode,
        MCPToolError,
        execution_error,
    )

    with with_correlation():
        try:
            guarded_kwargs = guard_tool_arguments(name, kwargs)
            return trusted_call_tool(name, **guarded_kwargs)
        except KeyError:
            all_static = sorted(t[0] for t in TOOL_DEFINITIONS)
            return {
                "error": MCPToolError(
                    code=MCPErrorCode.NOT_FOUND,
                    message=f"Unknown tool: {name!r}. Available (static): {all_static}",
                    tool_name=name,
                ).to_dict()
            }
        except SecurityError as exc:
            return {
                "error": MCPToolError(
                    code=MCPErrorCode.ACCESS_DENIED, message=str(exc), tool_name=name
                ).to_dict()
            }
        except ValueError as exc:
            from codomyrmex.model_context_protocol.errors import validation_error

            return {
                "error": validation_error(tool_name=name, message=str(exc)).to_dict()
            }
        except TimeoutError as exc:
            return {
                "error": MCPToolError(
                    code=MCPErrorCode.TIMEOUT,
                    message=str(exc),
                    tool_name=name,
                ).to_dict()
            }
        except Exception as exc:
            # Wrap other execution errors
            module_hint = name.split(".")[1] if "." in name else name
            return {"error": execution_error(name, exc, module=module_hint).to_dict()}


def get_skill_manifest() -> dict[str, Any]:
    """Return a PAI-compatible skill manifest for Codomyrmex.

    This can be consumed by PAI's skill routing system to understand
    what capabilities Codomyrmex provides.

    Returns:
        Dictionary with skill metadata, tools, workflows, and knowledge scope.
    """
    # Start with static schema
    static_tools: list[dict[str, Any]] = []
    for t in TOOL_DEFINITIONS:
        tname = t[0]
        cat = tname.split(".")[1] if "." in tname else "general"
        static_tools.append(
            {
                "name": tname,
                "description": t[1],
                "category": cat,
                "input_schema": t[3],
                "tags": manifest_tags(category=cat, explicit=None),
                "annotations": annotated_tool_schema({}, t[2])["annotations"],
            }
        )

    # Merge dynamic tools
    dynamic_list = discover_dynamic_tools()
    dynamic_tools: list[dict[str, Any]] = []
    for t in dynamic_list:
        name, description, handler, input_schema = t
        # Extract category from @mcp_tool metadata on the handler
        category = "general"
        explicit_tags = None
        if handler and hasattr(handler, "_mcp_tool_meta"):
            meta = handler._mcp_tool_meta
            category = meta.get("category", "general")
            raw_tags = meta.get("tags")
            if raw_tags:
                explicit_tags = raw_tags
        if category == "general" and "." in name:
            # Fallback: derive from dotted tool name prefix
            category = name.split(".")[1]
        dynamic_tools.append(
            {
                "name": name,
                "description": description,
                "category": category,
                "input_schema": input_schema,
                "tags": manifest_tags(category=category, explicit=explicit_tags),
                "annotations": annotated_tool_schema({}, handler)["annotations"],
            }
        )

    # Deduplicate: static definitions remain authoritative when names collide.
    seen: dict[str, dict[str, Any]] = {}
    for t in static_tools:
        seen[t["name"]] = t
    for t in dynamic_tools:
        seen.setdefault(t["name"], t)
    all_tools = sorted(seen.values(), key=lambda t: t["name"])

    return {
        "name": "Codomyrmex",
        "version": get_package_version(),
        "description": (
            "Modular coding workspace exposing 100+ modules for AI-assisted "
            "development, code analysis, testing, documentation, and automation."
        ),
        "upstream": "https://github.com/docxology/codomyrmex",
        "mcp_server": "codomyrmex-mcp-server",
        "tools": all_tools,
        "resources": [
            {"uri": r[0], "name": r[1], "description": r[2]}
            for r in RESOURCE_DEFINITIONS
        ],
        "prompts": [{"name": p[0], "description": p[1]} for p in PROMPT_DEFINITIONS],
        "workflows": [
            {
                "name": "codomyrmexVerify",
                "steps": [
                    "codomyrmex.pai_status",
                    "verify_capabilities()",
                ],
                "description": "Verify all Codomyrmex capabilities",
            },
            {
                "name": "codomyrmexTrust",
                "steps": [
                    "trust_all()",
                ],
                "description": "Trust Codomyrmex tools for full execution",
            },
            {
                "name": "analyze_and_test",
                "steps": [
                    "codomyrmex.list_modules",
                    "codomyrmex.module_info",
                    "codomyrmex.analyze_python",
                    "codomyrmex.run_tests",
                ],
                "description": "Discover → Analyze → Test a module",
            },
            {
                "name": "code_review",
                "steps": [
                    "codomyrmex.git_status",
                    "codomyrmex.git_diff",
                    "codomyrmex.search_codebase",
                    "codomyrmex.analyze_python",
                ],
                "description": "Review changes via git status → diff → search → analysis",
            },
            {
                "name": "pai_health_check",
                "steps": [
                    "codomyrmex.pai_status",
                    "codomyrmex.pai_awareness",
                    "codomyrmex.list_modules",
                ],
                "description": "Full PAI + Codomyrmex health assessment",
            },
            {
                "name": "hermes_external_skills",
                "steps": [
                    "codomyrmex.hermes_skills_resolve",
                    "codomyrmex.hermes_skills_list",
                    "codomyrmex.hermes_skills_validate_registry",
                    "codomyrmex.hermes_chat_session",
                    "codomyrmex.hermes_execute",
                ],
                "description": (
                    "Resolve registry skill_ids → Hermes -s names, list CLI skills, "
                    "optional validate, then chat/execute (profile + session merge automatic)"
                ),
            },
        ],
        "algorithm_mapping": {
            "OBSERVE": [
                "codomyrmex.list_modules",
                "codomyrmex.module_info",
                "codomyrmex.list_directory",
            ],
            "THINK": ["codomyrmex.analyze_python", "codomyrmex.search_codebase"],
            "PLAN": ["codomyrmex.read_file", "codomyrmex.json_query"],
            "BUILD": ["codomyrmex.write_file"],
            "EXECUTE": ["codomyrmex.run_command", "codomyrmex.run_tests"],
            "VERIFY": [
                "codomyrmex.git_status",
                "codomyrmex.git_diff",
                "codomyrmex.checksum_file",
            ],
            "LEARN": ["codomyrmex.pai_awareness", "codomyrmex.pai_status"],
        },
        "knowledge_scope": {
            "core_infrastructure": [
                "logging_monitoring",
                "config_management",
                "environment_setup",
                "events",
                "exceptions",
                "utils",
                "schemas",
                "concurrency",
                "compression",
                "serialization",
                "streaming",
            ],
            "ai_and_agents": [
                "agents",
                "llm",
                "model_context_protocol",
                "orchestrator",
                "prompt_engineering",
                "cerebrum",
                "agentic_memory",
                "inference_optimization",
                "model_ops",
                "model_registry",
                "model_evaluation",
                "prompt_testing",
            ],
            "code_and_analysis": [
                "coding",
                "static_analysis",
                "tree_sitter",
                "documentation",
                "git_operations",
                "build_synthesis",
                "testing",
                "validation",
                "pattern_matching",
                "dependency_injection",
            ],
            "data_and_processing": [
                "database_management",
                "vector_store",
                "cache",
                "data_lineage",
                "data_visualization",
                "graph_rag",
                "feature_store",
                "feature_flags",
                "search",
                "documents",
                "fpf",
                "scrape",
            ],
            "security_and_identity": [
                "security",
                "auth",
                "encryption",
                "privacy",
                "defense",
                "identity",
                "wallet",
                "governance",
            ],
            "infrastructure_and_ops": [
                "cloud",
                "containerization",
                "deployment",
                "ci_cd_automation",
                "networking",
                "telemetry",
                "performance",
                "metrics",
                "edge_computing",
                "service_mesh",
                "scheduler",
                "rate_limiting",
                "cost_management",
                "chaos_engineering",
                "migration",
                "observability_dashboard",
            ],
            "ui_and_interface": [
                "cli",
                "website",
                "terminal_interface",
                "ide",
                "visualization",
                "video",
                "audio",
                "multimodal",
                "accessibility",
                "i18n",
                "templating",
                "notification",
            ],
            "domain_and_simulation": [
                "bio_simulation",
                "finance",
                "logistics",
                "spatial",
                "education",
                "meme",
                "embodiment",
                "evolutionary_ai",
                "quantum",
                "smart_contracts",
                "market",
                "dark",
                "physical_management",
                "relations",
                "collaboration",
            ],
            "system_and_meta": [
                "system_discovery",
                "plugin_system",
                "skills",
                "tool_use",
                "tools",
                "module_template",
                "examples",
                "tests",
                "workflow_testing",
                "api",
            ],
        },
    }


def get_total_tool_count() -> int:
    """Get the total number of registered tools (static + dynamic)."""
    return len(get_tool_registry().list_tools())
