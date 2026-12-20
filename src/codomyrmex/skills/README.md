# skills

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: March 2026

## Overview

Module implementation, resources, and local coordination for Skills.

## Local skills storage

Set `CODOMYRMEX_SKILLS_DIR` to choose the skills directory used by CLI commands
and MCP tools. The default is the `skills/` directory next to this README. An
explicit `skills_dir` passed to `get_skills_manager()` takes precedence over the
environment variable.

You can list and use local skills without an upstream checkout. Listing does
not fetch from upstream; run an explicit skills sync to fetch or update it.

## Directory Contents
- `API_SPECIFICATION.md` – File
- `MCP_TOOL_SPECIFICATION.md` – File
- `PAI.md` – File
- `README.md` – File
- `SPEC.md` – File
- `__init__.py` – File
- `arscontexta/` – Subdirectory
- `composition/` – Subdirectory
- `discovery/` – Subdirectory
- `execution/` – Subdirectory
- `marketplace/` – Subdirectory
- `mcp_tools.py` – File
- `permissions/` – Subdirectory
- `py.typed` – File
- `skill_generator.py` – File
- `skill_loader.py` – File
- `skill_registry.py` – File
- `skill_runner.py` – File
- `skill_sync.py` – File
- `skill_updater.py` – File
- `skill_validator.py` – File
- `skills/` – Subdirectory
- `skills_manager.py` – File
- `testing/` – Subdirectory
- `versioning/` – Subdirectory

## Navigation
- **Parent Directory**: [codomyrmex](../README.md)
- **Project Root**: ../../../README.md

## Related Documents

- **Agents**: [AGENTS.md](AGENTS.md)
