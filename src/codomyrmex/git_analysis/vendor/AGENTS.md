# Codomyrmex Agents — src/codomyrmex/git_analysis/vendor

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: March 2026

## Purpose
Module implementation, resources, and local coordination for Vendor.

## Active Components
- `README.md` – Project file
- `SPEC.md` – Project file

`gitnexus/` is an optional local checkout (not a submodule, absent in a fresh
clone); see `SPEC.md` for the clone-and-build command.

## Operating Contracts
- Maintain alignment between code, documentation, and configured workflows.
- Ensure Model Context Protocol interfaces remain available for sibling agents.
- Record outcomes in shared telemetry and update TODO queues when necessary.

## Key Files
- `AGENTS.md` - Agent coordination and navigation
- `README.md` - Directory overview
- `README.md`
- `SPEC.md`

## Dependencies
- Inherits dependencies from the parent module. See `pyproject.toml` or `package.json` for global dependencies.

## Development Guidelines
- Follow the universal agent protocols defined in the root `AGENTS.md`.
- Adhere to the Python PEP 8 style guide and project-specific linting rules.
- Ensure all new features are accompanied by corresponding tests (zero-mock policy).

## Navigation Links
- **📁 Parent Directory**: [git_analysis](../README.md) - Parent directory documentation
- **🏠 Project Root**: ../../../../README.md - Main project documentation
