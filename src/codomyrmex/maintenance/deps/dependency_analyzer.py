import ast
import sys
from collections import defaultdict
from importlib.util import resolve_name
from pathlib import Path

from codomyrmex.logging_monitoring import get_logger, setup_logging

#!/usr/bin/env python3
"""Main entry point and utility functions

This module provides dependency_analyzer functionality including:
    pass
- 11 functions: main, __init__, extract_imports...
- 1 classes: DependencyAnalyzer

Usage:
    pass
    # Example usage here
"""


# Importing this module must not configure logging; main() does that.
logger = get_logger(__name__)

__all__ = ["DependencyAnalyzer"]


class DependencyAnalyzer:
    """Analyzes module dependencies for circular imports and hierarchy violations."""

    def __init__(self, project_root: str | Path):
        """
        Initialize the analyzer.

        Args:
            project_root: Root directory of the project
        """
        self.project_root = Path(project_root).resolve()
        self.logger = get_logger(self.__class__.__name__)
        self.src_path = self.project_root / "src" / "codomyrmex"
        self.imports: dict[str, set[str]] = defaultdict(set)
        self.modules: set[str] = set()
        self.circular_deps: list[tuple[str, str]] = []
        self.violations: list[dict[str, str]] = []

        # Define allowed dependency layers (from relationships.md)
        self.allowed_dependencies = {
            # Foundation layer (can import from nothing)
            "environment_setup": set(),
            "logging_monitoring": set(),
            "model_context_protocol": set(),
            # AI & Intelligence layer
            "ai_code_editing": {
                "logging_monitoring",
                "environment_setup",
                "model_context_protocol",
            },
            "pattern_matching": {"logging_monitoring", "environment_setup"},
            # Analysis & Quality layer
            "static_analysis": {"logging_monitoring"},
            "code": {"logging_monitoring"},
            "security": {"logging_monitoring", "static_analysis"},
            # Visualization layer
            "data_visualization": {"logging_monitoring"},
            # Build & Deploy layer
            "build_synthesis": {"logging_monitoring", "static_analysis"},
            "git_operations": {"logging_monitoring"},
            "containerization": {"logging_monitoring"},
            "ci_cd_automation": {
                "logging_monitoring",
                "build_synthesis",
                "containerization",
            },
            # Application layer
            "project_orchestration": {
                "logging_monitoring"
            },  # Can import from all, but validate
            "terminal_interface": set(),
            "system_discovery": {"logging_monitoring"},
            # Other modules
            "config_management": {"logging_monitoring"},
            "database_management": {"logging_monitoring"},
            "documentation": set(),  # Can import from all
            "api": {"logging_monitoring", "static_analysis"},
            "llm": {"logging_monitoring", "model_context_protocol"},
            "performance": {"logging_monitoring"},
            "spatial.three_d": {"logging_monitoring"},
            "physical_management": {"logging_monitoring"},
            "module_template": set(),
        }

    def extract_imports(self, file_path: Path) -> set[str]:
        """Extract all codomyrmex imports from a Python file."""
        imports = set()
        try:
            with open(file_path, encoding="utf-8") as f:
                content = f.read()

            tree = ast.parse(content, filename=str(file_path))
            package = None
            if file_path.is_relative_to(self.src_path):
                relative = file_path.parent.relative_to(self.src_path)
                package = ".".join(("codomyrmex", *relative.parts))

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("codomyrmex."):
                            module_name = alias.name.split(".")[1]  # Get module name
                            imports.add(module_name)
                elif isinstance(node, ast.ImportFrom):
                    source = node.module or ""
                    if node.level:
                        if package is None:
                            continue
                        try:
                            source = resolve_name("." * node.level + source, package)
                        except ImportError:
                            continue  # Relative import beyond the package root.
                    if source == "codomyrmex":
                        imports.update(
                            alias.name
                            for alias in node.names
                            if (self.src_path / alias.name).is_dir()
                        )
                    elif source.startswith("codomyrmex."):
                        imports.add(source.split(".")[1])

        except SyntaxError as e:
            logger.warning("Syntax error in %s: %s", file_path, e)
        except Exception as e:
            logger.error("Error parsing %s: %s", file_path, e)

        return imports

    def scan_module(self, module_name: str) -> None:
        """Scan a module for imports."""
        module_path = self.src_path / module_name
        self.modules.discard(module_name)
        self.imports.pop(module_name, None)
        if not module_path.is_dir():
            return

        module_imports: set[str] = set()
        for py_file in module_path.rglob("*.py"):
            if (
                py_file.name.startswith("test_")
                or "tests" in py_file.relative_to(module_path).parts
                or not py_file.is_file()
            ):
                continue
            self.modules.add(module_name)
            module_imports.update(self.extract_imports(py_file))

        # Imports within a package are not dependencies between modules.
        if module_name in self.modules:
            module_imports.discard(module_name)
            self.imports[module_name] = module_imports

    def scan_all_modules(self) -> None:
        """Scan all modules in the repository."""
        self.modules.clear()
        self.imports.clear()
        if not self.src_path.is_dir():
            logger.error("Source path not found: %s", self.src_path)
            return

        for item in sorted(self.src_path.iterdir()):
            if (
                item.is_dir()
                and not item.name.startswith("_")
                and item.name != "output"
            ):
                self.scan_module(item.name)

    def detect_circular_dependencies(self) -> list[tuple[str, str]]:
        """Return each directed import edge that belongs to at least one cycle."""
        importers: dict[str, set[str]] = defaultdict(set)
        for module in self.modules:
            for dependency in self.imports.get(module, set()) & self.modules:
                importers[dependency].add(module)

        circular = []
        for module in sorted(self.modules):
            # An edge module -> dependency is circular exactly when a path
            # leads from dependency back to module. Walk the reverse graph once.
            reachable: set[str] = set()
            pending = importers[module].copy()
            while pending:
                current = pending.pop()
                reachable.add(current)
                pending.update(importers[current] - reachable)
            for dependency in sorted(self.imports.get(module, set()) & reachable):
                circular.append((module, dependency))

        self.circular_deps = circular
        return circular

    def validate_dependency_hierarchy(self) -> list[dict[str, str]]:
        """Validate that modules follow the allowed dependency hierarchy."""
        violations = []

        for module, imports in self.imports.items():
            if module not in self.allowed_dependencies:
                # Unknown module - allow all imports for now
                continue

            allowed = self.allowed_dependencies[module]

            for imported_module in sorted(imports):
                if imported_module not in self.modules:
                    continue  # External import, skip

                # Special case: project_orchestration can import from all modules
                if module == "project_orchestration":
                    continue

                # Special case: documentation can import from all modules
                if module == "documentation":
                    continue

                if imported_module not in allowed:
                    violations.append(
                        {
                            "module": module,
                            "imported": imported_module,
                            "allowed": ", ".join(sorted(allowed))
                            if allowed
                            else "none",
                            "severity": "error",
                        }
                    )

        self.violations = violations
        return violations

    def generate_report(self) -> str:
        """Generate a human-readable dependency analysis report."""
        lines = [
            "# Dependency Analysis Report",
            "",
            f"*Analyzed {len(self.modules)} modules*",
            "",
            "## Circular Dependencies",
            "",
        ]

        if self.circular_deps:
            lines.append("❌ **Circular dependencies detected:**")
            lines.append("")
            for mod1, mod2 in self.circular_deps:
                lines.append(f"- `{mod1}` → `{mod2}` (circular dependency)")
            lines.append("")
        else:
            lines.append("✅ **No circular dependencies detected**")
            lines.append("")

        lines.extend(
            [
                "## Hierarchy Violations",
                "",
            ]
        )

        if self.violations:
            lines.append("❌ **Dependency hierarchy violations:**")
            lines.append("")
            lines.append(
                "| Module | Imported Module | Allowed Dependencies | Severity |"
            )
            lines.append("|--------|----------------|---------------------|----------|")

            for violation in self.violations:
                lines.append(
                    f"| {violation['module']} | {violation['imported']} | "
                    f"{violation['allowed']} | {violation['severity']} |"
                )
            lines.append("")
        else:
            lines.append("✅ **No hierarchy violations detected**")
            lines.append("")

        # Module dependency summary
        lines.extend(
            [
                "## Module Dependency Summary",
                "",
                "| Module | Number of Dependencies | Dependencies |",
                "|--------|----------------------|---------------|",
            ]
        )

        for module in sorted(self.modules):
            deps = sorted(self.imports.get(module, set()))
            deps_str = ", ".join(deps) if deps else "none"
            lines.append(f"| {module} | {len(deps)} | {deps_str} |")

        return "\n".join(lines)

    def generate_mermaid_graph(self) -> str:
        """Generate Mermaid diagram of module dependencies."""
        lines = [
            "```mermaid",
            "graph TD",
        ]

        # Add nodes
        for module in sorted(self.modules):
            lines.append(f"    {module.replace('_', '')}[{module}]")

        # Add edges (only show violations for clarity)
        for violation in self.violations:
            mod1 = violation["module"].replace("_", "")
            mod2 = violation["imported"].replace("_", "")
            lines.append(f"    {mod1} -->|violation| {mod2}")

        # Add circular dependency edges
        for mod1, mod2 in self.circular_deps:
            m1 = mod1.replace("_", "")
            m2 = mod2.replace("_", "")
            lines.append(f"    {m1} -.->|circular| {m2}")

        lines.append("```")

        return "\n".join(lines)

    def analyze(self) -> dict[str, any]:  # type: ignore
        """Run complete dependency analysis."""
        logger.info("Scanning modules for dependencies...")
        self.scan_all_modules()

        logger.info("Detecting circular dependencies...")
        circular = self.detect_circular_dependencies()

        logger.info("Validating dependency hierarchy...")
        violations = self.validate_dependency_hierarchy()

        return {
            "modules": sorted(self.modules),
            "imports": {k: sorted(v) for k, v in self.imports.items()},
            "circular_dependencies": circular,
            "violations": violations,
            "summary": {
                "total_modules": len(self.modules),
                "modules_with_imports": len(
                    [m for m in self.modules if self.imports.get(m)]
                ),
                "circular_count": len(circular),
                "violation_count": len(violations),
            },
        }


def main() -> int:
    """Main entry point."""
    setup_logging()
    repo_root = Path(__file__).resolve().parents[4]
    analyzer = DependencyAnalyzer(repo_root)

    logger.info("Starting dependency analysis...")
    results = analyzer.analyze()
    if not results["modules"]:
        print(f"No modules found under {analyzer.src_path}", file=sys.stderr)
        return 2

    # Print summary
    print("\n" + "=" * 60)
    print("Dependency Analysis Results")
    print("=" * 60)
    print(f"\nModules analyzed: {results['summary']['total_modules']}")
    print(f"Circular dependencies: {results['summary']['circular_count']}")
    print(f"Hierarchy violations: {results['summary']['violation_count']}")

    if results["circular_dependencies"]:
        print("\n❌ Circular dependencies found:")
        for mod1, mod2 in results["circular_dependencies"]:
            print(f"  - {mod1} → {mod2}")

    if results["violations"]:
        print("\n❌ Hierarchy violations found:")
        for violation in results["violations"][:10]:  # Show first 10
            print(
                f"  - {violation['module']} imports {violation['imported']} "
                f"(allowed: {violation['allowed']})"
            )
        if len(results["violations"]) > 10:
            print(f"  ... and {len(results['violations']) - 10} more")

    # Generate report file
    report_file = repo_root / "docs" / "modules" / "dependency-analysis.md"
    report_content = analyzer.generate_report()
    report_content += "\n\n" + analyzer.generate_mermaid_graph()

    report_file.parent.mkdir(parents=True, exist_ok=True)
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report_content)

    print(f"\n✅ Analysis report written to: {report_file}")

    # Return exit code based on issues
    if results["circular_dependencies"] or results["violations"]:
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
