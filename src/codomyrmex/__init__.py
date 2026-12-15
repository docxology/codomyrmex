"""Codomyrmex — modular coding workspace.

Specialized subpackages for AI-assisted development, analysis, testing,
documentation, and workflow automation. See package README and
``list_modules()`` for the live module list.
"""

# SIZE_OK: The package root intentionally centralizes the lazy module registry.

import pkgutil
from importlib.metadata import version
from pathlib import Path

from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


def _package_version() -> str:
    """Use the checkout for source imports, even beside an older installation."""
    package = Path(__file__).resolve().parent
    if package.parent.name == "src":
        project = package.parents[1] / "pyproject.toml"
        if project.is_file():
            import tomllib

            with project.open("rb") as stream:
                metadata = tomllib.load(stream)["project"]
            if metadata["name"] == "codomyrmex":
                return metadata["version"]
    return version("codomyrmex")


__version__ = _package_version()


def get_version() -> str:
    """Get the package version."""
    return __version__


def get_module_path() -> Path:
    """Get the absolute path to the package directory."""
    return Path(__file__).parent


def list_modules() -> list[str]:
    """Return sorted importable package modules, excluding loose files.

    The package root is a navigation surface for agents, so a top-level
    ``conftest.py`` or other support file must not be advertised as a module.
    """
    return sorted(
        name
        for _, name, is_package in pkgutil.iter_modules([str(get_module_path())])
        if is_package
    )


# Explicitly export major submodules for easier access
# Use lazy imports to avoid requiring all optional dependencies
_submodules = [
    "agentic_memory",
    "agents",
    "ai_gateway",
    "aider",
    "api",
    "audio",
    "auth",
    "autograd",
    "bio_simulation",
    "cache",
    "calendar_integration",
    "cerebrum",
    "ci_cd_automation",
    "cli",
    "cloud",
    "coding",
    "colony_kernel",
    "collaboration",
    "compression",
    "concurrency",
    "config_audits",
    "config_management",
    "config_monitoring",
    "container_optimization",
    "containerization",
    "cost_management",
    "crypto",
    "dark",
    "data_curation",
    "data_lineage",
    "data_visualization",
    "defense",
    "database_management",
    "demos",
    "dependency_injection",
    "deployment",
    "distillation",
    "distributed_training",
    "docs_gen",
    "documentation",
    "documents",
    "dpo",
    "edge_computing",
    "embodiment",
    "email",
    "encryption",
    "environment_setup",
    "eval_harness",
    "events",
    "evolutionary_ai",
    "examples",
    "exceptions",
    "feature_flags",
    "feature_store",
    "file_system",
    "finance",
    "formal_verification",
    "fpf",
    "git_analysis",
    "git_operations",
    "graph_rag",
    "ide",
    "identity",
    "image",
    "interpretability",
    "languages",
    "llm",
    "logging_monitoring",
    "logistics",
    "logit_processor",
    "lora",
    "maintenance",
    "manuscript",
    "market",
    "matmul_kernel",
    "meme",
    "ml_pipeline",
    "model_context_protocol",
    "model_merger",
    "model_ops",
    "module_template",
    "multimodal",
    "nas",
    "networking",
    "networks",
    "neural",
    "operating_system",
    "orchestrator",
    "pai_pm",
    "peft",
    "performance",
    "physical_management",
    "plugin_system",
    "privacy",
    "prompt_engineering",
    "quantization",
    "quantum",
    "relations",
    "release",
    "rlhf",
    "scrape",
    "search",
    "security",
    "semantic_router",
    "serialization",
    "simulation",
    "skills",
    "slm",
    "softmax_opt",
    "soul",
    "spatial",
    "ssm",
    "static_analysis",
    "synthetic_data",
    "system_discovery",
    "telemetry",
    "templating",
    "terminal_interface",
    "testing",
    "text_to_sql",
    "tokenizer",
    "tool_use",
    "tree_sitter",
    "utils",
    "validation",
    "vector_store",
    "video",
    "vision",
    "wallet",
    "website",
]


# Import submodules lazily with error handling
def __getattr__(name):
    """Lazy import submodules on first access."""
    if name in _submodules:
        import importlib

        try:
            module = importlib.import_module(f".{name}", __package__)
            globals()[name] = module
            return module
        except ImportError as e:
            raise ImportError(
                f"Failed to import {name}: {e}. You may need to install optional dependencies."
            ) from e
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# Eager imports for convenience.
# These are the "always available" modules
try:
    from . import exceptions, utils
except ImportError as e:
    logger.debug("Optional eager imports unavailable: %s", e)

__all__ = [
    "agentic_memory",
    "agents",
    "ai_gateway",
    "aider",
    "api",
    "audio",
    "auth",
    "autograd",
    "bio_simulation",
    "cache",
    "calendar_integration",
    "cerebrum",
    "ci_cd_automation",
    "cli",
    "cloud",
    "coding",
    "collaboration",
    "colony_kernel",
    "compression",
    "concurrency",
    "config_audits",
    "config_management",
    "config_monitoring",
    "container_optimization",
    "containerization",
    "cost_management",
    "crypto",
    "dark",
    "data_curation",
    "data_lineage",
    "data_visualization",
    "database_management",
    "defense",
    "demos",
    "dependency_injection",
    "deployment",
    "distillation",
    "distributed_training",
    "docs_gen",
    "documentation",
    "documents",
    "dpo",
    "edge_computing",
    "email",
    "embodiment",
    "encryption",
    "environment_setup",
    "eval_harness",
    "events",
    "evolutionary_ai",
    "examples",
    "exceptions",
    "feature_flags",
    "feature_store",
    "file_system",
    "finance",
    "formal_verification",
    "fpf",
    "get_module_path",
    "get_version",
    "git_analysis",
    "git_operations",
    "graph_rag",
    "ide",
    "identity",
    "image",
    "interpretability",
    "languages",
    "list_modules",
    "llm",
    "logging_monitoring",
    "logistics",
    "logit_processor",
    "lora",
    "maintenance",
    "manuscript",
    "market",
    "matmul_kernel",
    "meme",
    "ml_pipeline",
    "model_context_protocol",
    "model_merger",
    "model_ops",
    "module_template",
    "multimodal",
    "nas",
    "networking",
    "networks",
    "neural",
    "operating_system",
    "orchestrator",
    "pai_pm",
    "peft",
    "performance",
    "physical_management",
    "plugin_system",
    "privacy",
    "prompt_engineering",
    "quantization",
    "quantum",
    "relations",
    "release",
    "rlhf",
    "scrape",
    "search",
    "security",
    "semantic_router",
    "serialization",
    "simulation",
    "skills",
    "slm",
    "softmax_opt",
    "soul",
    "spatial",
    "ssm",
    "static_analysis",
    "synthetic_data",
    "system_discovery",
    "telemetry",
    "templating",
    "terminal_interface",
    "testing",
    "text_to_sql",
    "tokenizer",
    "tool_use",
    "tree_sitter",
    "utils",
    "validation",
    "vector_store",
    "video",
    "vision",
    "wallet",
    "website",
]
