# Codomyrmex Agents — tests/unit/release

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: August 2026

## Purpose
Validation coverage, fixtures, and regression checks for Release.

## Active Components
- `test_calver.py` – Calendar boundaries and package identity
- `test_test_evidence.py` – Source-bound release checks
- `PAI.md` – Project file
- `README.md` – Project file
- `SPEC.md` – Project file
- `test_mcp_tools_release.py` – Project file
- `test_release_cert.py` – Project file
- `test_release_comprehensive.py` – Project file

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
- `test_mcp_tools_release.py`
- `test_release_cert.py`
- `test_release_comprehensive.py`

## Dependencies
- Inherits dependencies from the parent module. See `pyproject.toml` or `package.json` for global dependencies.

## Development Guidelines
- Follow the universal agent protocols defined in the root `AGENTS.md`.
- Adhere to the Python PEP 8 style guide and project-specific linting rules.
- Ensure all new features are accompanied by corresponding tests (zero-mock policy).

## Navigation Links
- **📁 Parent Directory**: [unit](../README.md) - Parent directory documentation
- **🏠 Project Root**: ../../../../../README.md - Main project documentation
