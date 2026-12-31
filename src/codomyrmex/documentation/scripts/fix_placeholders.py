"""Replace placeholder test and documentation specifications."""

from pathlib import Path

if __package__:
    from ._repair import directories, eligible, options
else:
    from _repair import directories, eligible, options

# The generated block is also used in populated files with real navigation.
# Only the block itself is safe to replace in such files.
GENERATED_BLOCK = """## Core Concept
[DESCRIBE THE CORE ARCHITECTURAL OR FUNCTIONAL CONCEPT OF {module_name}]

## Functional Requirements
- [REQUIREMENT 1: Describe a specific capability]
- [REQUIREMENT 2: Describe another specific capability]

## Modularity & Interfaces
- Inputs: [DESCRIBE INPUTS]
- Outputs: [DESCRIBE OUTPUTS]
- Dependencies: [LIST DEPENDENCIES]

## Coherence
[DESCRIBE HOW THIS COMPONENT FITS INTO THE LARGER CODOMYRMEX SYSTEM]"""

TEST_SPEC_TEMPLATE = """# {module_name} - Test Specification

**Version**: v0.1.0 | **Status**: Active | **Last Updated**: January 2026

## Purpose
This directory contains **{test_type}** for the parent module. These tests ensure code correctness, regression prevention, and adherence to functional requirements.

## Design Principles
- **Isolation**: Tests should not depend on external state (unless integration tests).
- **Determinism**: Tests must consistently pass or fail.
- **Coverage**: Aim for high branch coverage.

## Functional Requirements
1.  **Execution**: Must run via `pytest`.
2.  **Reporting**: Must report failures clearly with context.

## Navigation
{navigation}
"""

DOC_SPEC_TEMPLATE = """# {module_name} - Documentation Specification

**Version**: v0.1.0 | **Status**: Active | **Last Updated**: January 2026

## Purpose
This directory contains **{doc_type}** documentation. It serves to educate users and developers about specific aspects of the system.

## Design Principles
- **Clarity**: Use simple, direct language.
- **Accuracy**: Content must be verified against current code.
- **Examples**: "Show, don't tell" where possible.

## Functional Requirements
1.  **Format**: Markdown (`.md`).
2.  **Links**: All relative links must be valid.

## Navigation
{navigation}
"""


def fix_placeholders(root_dir, *, apply: bool = True):
    """Replace only recognized SPEC templates in first-party directories."""
    root = Path(root_dir)
    for folder, files in directories(root):
        path = folder / "SPEC.md"
        if "SPEC.md" not in files or not eligible(path):
            continue
        content = path.read_bytes().decode("utf-8")
        name = folder.name
        newline = "\r\n" if "\r\n" in content else "\n"
        block = GENERATED_BLOCK.format(module_name=name).replace("\n", newline)
        # The legacy one-line stubs must occupy the entire file. Headings and
        # references to requirements in a written document are ordinary text.
        if (
            content.strip() not in {"Requirement 1", "Core Concept"}
            and block not in content
        ):
            continue

        links = []
        if folder != root and (folder.parent / "README.md").is_file():
            links.append("- [Parent](../README.md)")
        if (root / "README.md").is_file():
            prefix = "../" * len(folder.relative_to(root).parts)
            links.append(f"- [Root]({prefix}README.md)")
        navigation = "\n".join(links) or "See the files in this directory."
        if name in {"tests", "unit", "integration", "fixtures"}:
            test_type = {"unit": "Unit Tests", "integration": "Integration Tests"}
            result = TEST_SPEC_TEMPLATE.format(
                module_name=name,
                test_type=test_type.get(name, "Tests"),
                navigation=navigation,
            )
        elif name in {"docs", "tutorials", "examples"}:
            result = DOC_SPEC_TEMPLATE.format(
                module_name=name,
                doc_type="Tutorials" if name == "tutorials" else "Documentation",
                navigation=navigation,
            )
        else:
            continue
        if block in content:
            body = result[result.index("## Purpose") : result.index("## Navigation")]
            result = content.replace(block, body.rstrip().replace("\n", newline), 1)
        print(path.relative_to(root))
        if apply:
            path.write_bytes(result.encode("utf-8"))


if __name__ == "__main__":
    args = options(__doc__)
    fix_placeholders(args.repo_root, apply=args.apply)
