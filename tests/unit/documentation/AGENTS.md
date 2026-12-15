# Codomyrmex Agents — tests/unit/documentation

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: August 2026

## Purpose
Documentation tooling, generated references, and publishing assets for Documentation.

## Active Components
- `PAI.md` – Project file
- `README.md` – Project file
- `SPEC.md` – Project file
- `__init__.py` – Project file
- `integration/` – Directory containing integration components
- `test_bootstrap_agents_readmes.py` – Project file
- `test_doc_generation.py` – Project file
- `test_doc_linter.py` – Project file
- `test_documentation.py` – Project file
- `test_documentation_scan_report.py` – Project file
- `test_documentation_website.py` – Project file
- `test_education.py` – Project file
- `test_maintenance.py` – Project file
- `test_markdown.py` – Project file
- `test_mounted_baselines.py` – Real isolated Git history and rendered ZIP comparisons
- `test_pai_generation.py` – Project file
- `test_quality_comprehensive.py` – Project file
- `test_rasp_audit.py` – Project file
- `unit/` – Directory containing unit components

## Operating Contracts
- Maintain alignment between code, documentation, and configured workflows.
- Ensure Model Context Protocol interfaces remain available for sibling agents.
- Record outcomes in shared telemetry and update TODO queues when necessary.

## Key Files
- `AGENTS.md` - Agent coordination and navigation
- `README.md` - Directory overview
- `PAI.md`
- `README.md`
- `SPEC.md`
- `__init__.py`
- `test_bootstrap_agents_readmes.py`
- `test_doc_generation.py`
- `test_doc_linter.py`
- `test_documentation.py`
- `test_documentation_scan_report.py`
- `test_documentation_website.py`
- `test_education.py`
- `test_maintenance.py`
- `test_markdown.py`
- `test_pai_generation.py`
- `test_quality_comprehensive.py`
- `test_rasp_audit.py`

## Dependencies
- Inherits dependencies from the parent module. See `pyproject.toml` or `package.json` for global dependencies.

## Development Guidelines
- Follow the universal agent protocols defined in the root `AGENTS.md`.
- Adhere to the Python PEP 8 style guide and project-specific linting rules.
- Ensure all new features are accompanied by corresponding tests (zero-mock policy).

## Navigation Links
- **📁 Parent Directory**: [unit](../README.md) - Parent directory documentation
- **🏠 Project Root**: ../../../../../README.md - Main project documentation
