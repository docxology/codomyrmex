# Codomyrmex Agents — src/codomyrmex/languages/typescript

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: March 2026

## Purpose
Automation and utility scripts.

## Active Components
- `README.md` – Project file
- `__init__.py` – Project file
- `manager.py` – Project file

## Operating Contracts
- Maintain alignment between code, documentation, and configured workflows.
- Ensure Model Context Protocol interfaces remain available for sibling agents.
- Record outcomes in shared telemetry and update TODO queues when necessary.

## Key Files
- `AGENTS.md` - Agent coordination and navigation
- `README.md` - Directory overview
- `README.md`
- `__init__.py`
- `manager.py`

## Dependencies
- Inherits dependencies from the parent module. See `pyproject.toml` or `package.json` for global dependencies.

## Development Guidelines
- Follow the universal agent protocols defined in the root `AGENTS.md`.
- Adhere to the Python PEP 8 style guide and project-specific linting rules.
- Ensure all new features are accompanied by corresponding tests (zero-mock policy).
- Use `tests/languages/test_typescript.py` with a local runtime. Do not use
  on-demand package downloads for detection or snippet execution.

## Navigation Links
- **📁 Parent Directory**: [languages](../README.md) - Parent directory documentation
- **🏠 Project Root**: ../../../../README.md - Main project documentation

## Related Documents

- **Spec**: [SPEC.md](SPEC.md)
