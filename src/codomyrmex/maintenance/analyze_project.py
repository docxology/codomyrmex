import argparse
import json
import os
import tomllib
from pathlib import Path
from typing import Any

from codomyrmex.logging_monitoring import get_logger

#!/usr/bin/env python3
"""Main entry point and utility functions

This module provides analyze_project functionality including:
    pass
- 5 functions: analyze_project_structure, analyze_dependencies, analyze_code_quality...
- 0 classes:
    pass

Usage:
    pass
    # Example usage here
"""
logger = get_logger(__name__)
logger = get_logger(__name__)


def analyze_project_structure(root_path: str | Path | None = None) -> dict[str, Any]:
    """Analyze a directory, defaulting to the source checkout."""
    project_root = (
        Path(root_path).resolve()
        if root_path is not None
        else Path(__file__).resolve().parents[3]
    )
    if not project_root.is_dir():
        raise NotADirectoryError(project_root)

    structure = {"directories": {}, "files": {}, "total_size": 0, "file_types": {}}

    for root, dirs, files in os.walk(project_root):
        # Skip common directories
        skip_dirs = {
            ".git",
            "__pycache__",
            ".pytest_cache",
            ".venv",
            "node_modules",
        }
        dirs[:] = [d for d in dirs if d not in skip_dirs]

        rel_root = os.path.relpath(root, project_root)

        if rel_root == ".":
            rel_root = "root"

        structure["directories"][rel_root] = {
            "subdirs": len(dirs),
            "files": len(files),
            "files_list": [f for f in files if not f.startswith(".")],
        }

        for file in files:
            if file.startswith("."):
                continue

            file_path = os.path.join(root, file)
            file_size = os.path.getsize(file_path)
            structure["total_size"] += file_size

            # Track file types
            ext = Path(file).suffix.lower()
            if ext not in structure["file_types"]:
                structure["file_types"][ext] = []
            structure["file_types"][ext].append(file)

    return structure


def analyze_dependencies() -> dict[str, Any]:
    """Analyze project dependencies."""
    deps = {
        "python_requires": ">=3.10",
        "main_dependencies": [],
        "dev_dependencies": [],
        "total_count": 0,
    }

    # Read pyproject.toml if available
    pyproject_path = Path(__file__).parent.parent.parent.parent / "pyproject.toml"
    if pyproject_path.exists():
        try:
            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)

            if "project" in data and "dependencies" in data["project"]:
                deps["main_dependencies"] = data["project"]["dependencies"]

            if (
                "tool" in data
                and "uv" in data["tool"]
                and "dev-dependencies" in data["tool"]["uv"]
            ):
                deps["dev_dependencies"] = data["tool"]["uv"]["dev-dependencies"]

        except ImportError:
            print("tomllib not available, skipping pyproject.toml analysis")
        except Exception as e:
            print(f"Error reading pyproject.toml: {e}")

    deps["total_count"] = len(deps["main_dependencies"]) + len(deps["dev_dependencies"])
    return deps


def analyze_code_quality() -> dict[str, Any]:
    """Analyze code quality metrics."""
    quality = {
        "total_python_files": 0,
        "test_files": 0,
        "documentation_files": 0,
        "has_tests": False,
        "has_docs": False,
        "has_ci": False,
        "has_linting": False,
    }

    project_root = Path(__file__).parent.parent.parent.parent

    # Count Python files
    for py_file in project_root.rglob("*.py"):
        quality["total_python_files"] += 1
        if py_file.name.startswith("test_") or "test" in py_file.parts:
            quality["test_files"] += 1

    # Count documentation files
    for _md_file in project_root.rglob("*.md"):
        quality["documentation_files"] += 1

    # Check for testing setup
    quality["has_tests"] = (project_root / "testing").exists() or (
        project_root / "tests"
    ).exists()

    # Check for CI configuration
    quality["has_ci"] = (project_root / ".github" / "workflows").exists()

    # Check for linting configuration
    quality["has_linting"] = (
        (project_root / "pyproject.toml").exists()
        or (project_root / ".flake8").exists()
        or (project_root / "setup.cfg").exists()
    )

    return quality


def generate_report(structure: dict, deps: dict, quality: dict) -> str:
    """Generate an analysis report."""
    report = []
    report.append("# Codomyrmex Project Analysis Report")
    report.append("=" * 50)
    report.append("")

    # Project Structure
    report.append("## Project Structure")
    total_size = structure.get("total_size", 0)
    report.append(f"- **Total Size**: {total_size / 1024 / 1024:.2f} MB")
    report.append(f"- **Directories**: {len(structure.get('directories', {}))}")
    report.append(f"- **Python Files**: {quality.get('total_python_files', 0)}")
    report.append(f"- **Documentation Files**: {quality.get('documentation_files', 0)}")
    report.append("")

    # File Types
    report.append("## File Types")
    for ext, files in sorted(structure.get("file_types", {}).items()):
        report.append(f"- **{ext}**: {len(files)} files")
    report.append("")

    # Dependencies
    report.append("## Dependencies")
    report.append(f"- **Main Dependencies**: {len(deps.get('main_dependencies', []))}")
    report.append(f"- **Dev Dependencies**: {len(deps.get('dev_dependencies', []))}")
    report.append(f"- **Total Dependencies**: {deps.get('total_count', 0)}")
    report.append("")

    # Code Quality
    report.append("## Code Quality")
    report.append(f"- **Has Tests**: {'✅' if quality.get('has_tests') else '❌'}")
    report.append(f"- **Has CI**: {'✅' if quality.get('has_ci') else '❌'}")
    report.append(f"- **Has Linting**: {'✅' if quality.get('has_linting') else '❌'}")
    total_py = quality.get("total_python_files", 0)
    test_files = quality.get("test_files", 0)
    report.append(f"- **Test Coverage**: {test_files}/{total_py} files")
    report.append("")

    # Recommendations
    report.append("## Recommendations")
    if not quality.get("has_tests"):
        report.append("- ⚠️  Consider adding tests for better code reliability")
    if not quality.get("has_ci"):
        report.append("- ⚠️  Consider adding GitHub Actions for continuous integration")
    if not quality.get("has_linting"):
        report.append("- ⚠️  Consider adding code linting configuration")
    if total_py > 100 and test_files < total_py * 0.5:
        report.append("- ⚠️  Consider increasing test coverage")
    report.append("")

    return "\n".join(report)


def main():
    """Main function to run the analysis."""
    parser = argparse.ArgumentParser(description="Analyze Codomyrmex project structure")
    parser.add_argument("--output", "-o", help="Output file for the report")
    parser.add_argument("--json", action="store_true", help="Output JSON format")

    args = parser.parse_args()

    print("🔍 Analyzing Codomyrmex project...")

    # Run analyses
    structure = analyze_project_structure()
    deps = analyze_dependencies()
    quality = analyze_code_quality()

    if args.json:
        # Output JSON
        result = {"structure": structure, "dependencies": deps, "quality": quality}

        if args.output:
            with open(args.output, "w") as f:
                json.dump(result, f, indent=2)
        else:
            print(json.dumps(result, indent=2))
    else:
        # Output human-readable report
        report = generate_report(structure, deps, quality)

        if args.output:
            with open(args.output, "w") as f:
                f.write(report)
        else:
            print(report)

    print("✅ Analysis complete!")


if __name__ == "__main__":
    main()
