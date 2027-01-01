"""Restore missing and placeholder specifications for script directories."""

from pathlib import Path

if __package__:
    from ._repair import directories, eligible, options
else:
    from _repair import directories, eligible, options

WRAPPER_TEMPLATE = """# scripts/{module_name} - Functional Specification

**Version**: v0.1.0 | **Status**: Active | **Last Updated**: January 2026

## Purpose

This module contains the **automation scripts** and **CLI entry points** for the `{module_name}` system. Its primary function is to expose the core library functionality (located in `src/codomyrmex/{module_name}`) to the terminal and CI/CD pipelines.

## Design Principles

### Modularity
- **Thin Wrapper**: Scripts should contain minimal business logic, delegating immediately to `src` modules.
- **CLI Standard**: Uses `argparse` or `click` (via `kit`) for consistent flag handling.

### Internal Coherence
- **Reflection**: The directory structure mirrors `src/codomyrmex` to make finding the "executable version" of a library intuitive.

## Functional Requirements

### Core Capabilities
1.  **Orchestration**: CLI signals triggering library logic.
2.  **Output formatting**: JSON/Text output modes for machine/human consumption.

## Interface Contracts

### Public API
- Check `AGENTS.md` or run with `--help` for specific command usage.

### Dependencies
- **Core Library**: `codomyrmex.{module_name}`.

## Navigation

{navigation}
"""


def fix_script_specs(root_dir, *, apply: bool = True):
    """Repair missing, empty or placeholder specs in immediate subdirectories."""
    scripts = Path(root_dir)
    root = scripts.parent
    if not scripts.is_dir():
        raise NotADirectoryError(scripts)
    for path, _ in directories(root, within=Path(scripts.name), max_depth=1):
        if path.parent != scripts or path.name.startswith("__"):
            continue
        spec = path / "SPEC.md"
        if not eligible(spec):
            continue
        if spec.exists():
            content = spec.read_text(encoding="utf-8")
            if content.strip() not in {
                "",
                f"[Functional requirements for {path.name}]",
                f"[Functional requirements for scripts/{path.name}]",
            }:
                continue
        links = {
            "Human documentation": "README.md",
            "Technical documentation": "AGENTS.md",
            "Library specification": f"../../src/codomyrmex/{path.name}/SPEC.md",
        }
        navigation = [
            f"- [{name}]({target})"
            for name, target in links.items()
            if (path / target).is_file()
        ]
        result = WRAPPER_TEMPLATE.format(
            module_name=path.name,
            navigation="\n".join(navigation) or "See the scripts in this directory.",
        )
        print(spec.relative_to(root))
        if apply:
            spec.write_text(result, encoding="utf-8")


if __name__ == "__main__":
    args = options(__doc__)
    fix_script_specs(args.repo_root / "scripts", apply=args.apply)
