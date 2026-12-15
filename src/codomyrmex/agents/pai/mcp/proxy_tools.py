"""Core MCP proxy tool implementations for Codomyrmex module introspection and execution.

Provides tool_list_modules, tool_module_info, tool_call_module_function,
tool_run_tests, tool_list_workflows, and tool_pai_status for the MCP server.
"""

import importlib
import inspect
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)

_TEST_TIMEOUT: int = int(os.getenv("CODOMYRMEX_TEST_TIMEOUT", "120"))

_PROJECT_ROOT = Path(__file__).resolve().parents[5]


def get_package_version() -> str:
    """Use the same version for MCP manifests as for Python callers."""
    from codomyrmex import get_version

    return get_version()


def tool_list_modules(**_kwargs: Any) -> dict[str, Any]:
    """list all available Codomyrmex modules."""
    import codomyrmex

    modules = codomyrmex.list_modules()
    return {"modules": modules, "count": len(modules)}


def tool_module_info(*, module_name: str) -> dict[str, Any]:
    """Get info about a specific Codomyrmex module (docstring, exports, path)."""
    try:
        mod = importlib.import_module(f"codomyrmex.{module_name}")
    except ImportError as exc:
        return {"error": f"Module not found: {module_name}", "detail": str(exc)}

    exports = getattr(mod, "__all__", [n for n in dir(mod) if not n.startswith("_")])
    doc = (mod.__doc__ or "").strip()
    mod_path = getattr(mod, "__file__", None)

    return {
        "module": module_name,
        "docstring": doc[:500] if doc else None,
        "exports": exports[:50],
        "export_count": len(exports),
        "path": str(mod_path) if mod_path else None,
    }


def tool_list_module_functions(*, module: str = "") -> dict[str, Any]:
    """list all public callable functions in a Codomyrmex module.

    Args:
        module: Module path (e.g. 'encryption', 'cache', 'validation').
                Automatically prefixed with 'codomyrmex.'.

    Returns:
        dict with function names, signatures, and docstrings.
    """
    full_path = (
        f"codomyrmex.{module}" if not module.startswith("codomyrmex.") else module
    )
    try:
        mod = importlib.import_module(full_path)
    except ImportError as e:
        return {"error": f"Module {full_path} not found: {e}"}

    functions = []
    for name, obj in inspect.getmembers(mod, inspect.isfunction):
        if name.startswith("_"):
            continue
        try:
            sig = str(inspect.signature(obj))
        except (ValueError, TypeError):
            sig = "(...)"
        doc = inspect.getdoc(obj) or ""
        if len(doc) > 200:
            doc = doc[:200] + "..."
        functions.append({"name": name, "signature": sig, "docstring": doc})

    classes = []
    for name, obj in inspect.getmembers(mod, inspect.isclass):
        if name.startswith("_"):
            continue
        doc = inspect.getdoc(obj) or ""
        if len(doc) > 200:
            doc = doc[:200] + "..."
        methods = [
            m
            for m in dir(obj)
            if not m.startswith("_") and callable(getattr(obj, m, None))
        ]
        classes.append({"name": name, "docstring": doc, "public_methods": methods[:20]})

    return {
        "module": full_path,
        "functions": functions,
        "classes": classes,
        "total_callables": len(functions) + len(classes),
    }


# Modules considered safe for runtime function invocation via
# tool_call_module_function. Modules with I/O, subprocess, or volatile
# side effects are excluded; add new entries only after a security review.
_ALLOWED_MODULE_PREFIXES: frozenset[str] = frozenset(
    {
        "codomyrmex.encryption.",
        "codomyrmex.validation.",
        "codomyrmex.serialization.",
        "codomyrmex.static_analysis.",
        "codomyrmex.search.",
        "codomyrmex.schemas.",
        "codomyrmex.metrics.",
        "codomyrmex.relations.",
        "codomyrmex.strategy.",
        "codomyrmex.skills.",
        "codomyrmex.soul.",
        "codomyrmex.text_to_sql.",
        "codomyrmex.logging_monitoring.",
        # Only reviewed sub-modules, never the broad top-level prefix.
        "codomyrmex.model_context_protocol.quality.",
        "codomyrmex.model_context_protocol.decorators.",
        "codomyrmex.model_context_protocol.errors.",
    }
)

# Functions reachable through _ALLOWED_MODULE_PREFIXES that are nevertheless
# destructive.  A resolved callable whose __qualname__ or __name__ appears in
# this set is refused regardless of how its module was reached.
_DENIED_FUNCTIONS: frozenset[str] = frozenset(
    {
        # model_context_protocol.tools — excluded by prefix narrowing above,
        # listed here as defence-in-depth.
        "run_shell_command",
        "run_command",
    }
)


def tool_call_module_function(
    *, function: str = "", kwargs: dict | None = None
) -> dict[str, Any]:
    """Call any public function from any Codomyrmex module.

    Args:
        function: Fully qualified function path (e.g. 'encryption.encrypt').
                  Will be auto-prefixed with 'codomyrmex.' if not already.
        kwargs: Keyword arguments to pass to the function.

    Returns:
        dict with 'result' key (function return value) or 'error' key.
    """
    if kwargs is None:
        kwargs = {}
    if not function.startswith("codomyrmex."):
        function = f"codomyrmex.{function}"

    parts = function.rsplit(".", 1)
    if len(parts) != 2:
        return {
            "error": f"Invalid function path: {function!r}. Expected 'module.function'."
        }

    module_path, func_name = parts
    if func_name.startswith("_"):
        return {"error": f"Cannot call private function {func_name!r}."}

    # Security: only allow calls into reviewed modules
    if not any(module_path.startswith(p) for p in _ALLOWED_MODULE_PREFIXES):
        return {
            "error": (
                f"Function {func_name!r} is unavailable because module "
                f"{module_path} is not in the allowed list for "
                f"runtime function invocation. Allowed prefixes: "
                f"{sorted(_ALLOWED_MODULE_PREFIXES)}"
            ),
            # Keep the discovery response shape stable without importing an
            # unreviewed module merely to enumerate its callables.
            "available": [],
        }

    try:
        mod = importlib.import_module(module_path)
    except ImportError as e:
        return {"error": f"Module {module_path} not found: {e}"}

    # Defence-in-depth: refuse known destructive callables even if
    # their module passed the prefix check.
    resolved_name = getattr(mod, func_name, None)
    if resolved_name is not None and (
        getattr(resolved_name, "__qualname__", None) in _DENIED_FUNCTIONS
        or getattr(resolved_name, "__name__", None) in _DENIED_FUNCTIONS
    ):
        return {
            "error": (
                f"Function {func_name!r} is denied for security reasons "
                f"regardless of its module path."
            ),
            "available": [],
        }
    func = resolved_name

    if func is None or not callable(func):
        available = [
            n
            for n in dir(mod)
            if not n.startswith("_") and callable(getattr(mod, n, None))
        ]
        return {
            "error": f"Function {func_name!r} not found in {module_path}.",
            "available": available[:30],
        }

    try:
        result = func(**kwargs)
        try:
            import json as _json

            _json.dumps(result)
        except (TypeError, ValueError):
            result = str(result)
        return {"result": result}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def tool_get_module_readme(*, module: str = "") -> dict[str, Any]:
    """Read the README.md for a Codomyrmex module.

    Args:
        module: Module name (e.g. 'encryption', 'cache').

    Returns:
        dict with README contents or error.
    """
    full_path = (
        f"codomyrmex.{module}" if not module.startswith("codomyrmex.") else module
    )
    try:
        mod = importlib.import_module(full_path)
    except ImportError as e:
        return {"error": f"Module {full_path} not found: {e}"}

    mod_dir = Path(getattr(mod, "__file__", "")).parent
    readme = mod_dir / "README.md"
    if not readme.exists():
        spec = mod_dir / "SPEC.md"
        if spec.exists():
            readme = spec
        else:
            return {"error": f"No README.md or SPEC.md found in {mod_dir}"}

    content = readme.read_text()
    full_length = len(content)
    truncated = full_length > 5000
    if truncated:
        content = content[:5000] + "\n\n... (truncated)"

    return {
        "module": full_path,
        "path": str(readme),
        "content": content,
        "truncated": truncated,
        "full_length": full_length,
    }


def tool_pai_status(**_kwargs: Any) -> dict[str, Any]:
    """Get PAI installation status via PAIBridge."""
    from codomyrmex.agents.pai import PAIBridge

    bridge = PAIBridge()
    return bridge.get_status()


def tool_pai_awareness(**_kwargs: Any) -> dict[str, Any]:
    """Get full PAI awareness data (missions, projects, tasks, TELOS, memory)."""
    try:
        from codomyrmex.website.data_provider import DataProvider

        dp = DataProvider(root_dir=_PROJECT_ROOT, start_push=False)
        return dp.get_pai_awareness_data()
    except (ImportError, AttributeError, OSError) as exc:
        logger.warning("PAI awareness data unavailable: %s", exc)
        return {"error": str(exc)}


def tool_run_tests(
    *, module: str | None = None, verbose: bool = False
) -> dict[str, Any]:
    """Run pytest for a specific module or the whole project."""
    cmd = [sys.executable, "-m", "pytest"]
    if module:
        # ``tests`` is a repository-level surface, not a package below
        # ``src/codomyrmex``. Accept dotted or slash-separated module names,
        # but reject traversal and shell-like values before constructing a
        # subprocess argument.
        raw_module = module.strip().replace("\\", "/")
        raw_parts = tuple(raw_module.split("/"))
        if any(part in {".", ".."} for part in raw_parts):
            return {"error": "module path traversal is not permitted"}
        normalized_module = raw_module.replace(".", "/")
        parts = tuple(part for part in normalized_module.split("/") if part)
        if not parts or any(not part.isidentifier() for part in parts):
            return {"error": "module must contain only Python identifier path parts"}
        test_root = (_PROJECT_ROOT / "tests" / "unit").resolve()
        test_path = test_root.joinpath(*parts).resolve()
        if test_root not in test_path.parents and test_path != test_root:
            return {"error": "module path escapes the repository test root"}
        if not test_path.is_dir():
            return {
                "error": f"No unit-test directory found for module '{module}'",
                "expected_path": str(test_path),
            }
        cmd.append(str(test_path))
    if verbose:
        cmd.append("-v")
    cmd.append("--tb=short")

    try:
        result = subprocess.run(
            cmd,
            cwd=str(_PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=_TEST_TIMEOUT,
        )
        return {
            "returncode": result.returncode,
            "passed": result.returncode == 0,
            "stdout": result.stdout[-2000:] if result.stdout else "",
            "stderr": result.stderr[-1000:] if result.stderr else "",
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Test execution timed out ({_TEST_TIMEOUT}s limit)"}
    except (subprocess.SubprocessError, OSError) as exc:
        return {"error": str(exc)}


# Directory documentation that lives beside workflow definitions but is not a
# workflow itself. Shared with ``codomyrmex doctor``'s workflow check.
WORKFLOW_DOC_FILES: frozenset[str] = frozenset(
    {"AGENTS.md", "README.md", "SPEC.md", "PAI.md"}
)


def tool_list_workflows(project_root=None, **_kwargs: Any) -> dict[str, Any]:
    """list available Claude Code workflows from .agent/workflows.

    Parses YAML frontmatter to extract descriptions.

    Args:
        project_root: Optional override for the project root directory.
            Falls back to the module-level ``_PROJECT_ROOT`` when *None*.
    """
    root = Path(project_root) if project_root is not None else _PROJECT_ROOT
    workflows_dir = root / ".agent" / "workflows"
    if not workflows_dir.exists():
        return {"workflows": [], "count": 0, "error": "No workflow directory found"}

    results = []
    warnings = []

    for item in sorted(workflows_dir.glob("*.md")):
        if item.name in WORKFLOW_DOC_FILES:
            continue
        try:
            content = item.read_text(encoding="utf-8")
            # Parse YAML frontmatter
            description = "No description"
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    try:
                        frontmatter = yaml.safe_load(parts[1])
                        if isinstance(frontmatter, dict):
                            description = frontmatter.get("description", description)
                    except yaml.YAMLError:
                        warnings.append(f"Invalid YAML frontmatter in {item.name}")

            results.append(
                {
                    "name": item.stem,  # filename without .md
                    "description": description,
                    "filepath": str(item),
                    "size_bytes": item.stat().st_size,
                }
            )
        except OSError as e:
            warnings.append(f"Failed to read {item.name}: {e}")

    return {
        "workflows": sorted(results, key=lambda x: x["name"]),
        "count": len(results),
        "warnings": warnings,
    }
