# website

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: March 2026

## Overview

Start the Admin dashboard from a checkout with `uv run python scripts/website/launch_dashboard.py`.
Visit the printed loopback URL (normally `http://127.0.0.1:8787/`), or add
`--open` to open the ready page once. Use `--port 0` for an available port.
Generation replaces the dedicated `output/website` directory. Keep personal
files outside it and do not publish the generated snapshot: it can contain
local paths, configuration names and project details.

Press **Alt+K** to find a page. Use **Agents** to explore integrations,
**Dispatch** to run an agent, **MCP Tools**
to check the MCP catalog and **Awareness** for PAI skills. Catalog membership
does not imply a running service or approval to use a tool. See the
[dashboard setup guide](https://github.com/docxology/codomyrmex/blob/main/docs/pai/dashboard-setup.md) for the optional
Project Manager and the [API reference](API_SPECIFICATION.md) for automation.

## Directory Contents
- `API_SPECIFICATION.md` – File
- `CHANGELOG.md` – File
- `MCP_TOOL_SPECIFICATION.md` – File
- `PAI.md` – File
- `README.md` – File
- `SECURITY.md` – File
- `SPEC.md` – File
- `USAGE_EXAMPLES.md` – File
- `__init__.py` – File
- `accessibility/` – Subdirectory
- `architecture_layers.yaml` – File
- `assets/` – Subdirectory
- `data_provider.py` – File
- `generator.py` – File
- `handlers/` – Subdirectory
- `health_mixin.py` – File
- `launch.py` – Shared launch and readiness checks
- `pai_mixin.py` – File
- `py.typed` – File
- `requirements.template.txt` – File
- `server.py` – File
- `templates/` – Subdirectory

## Navigation
- **Parent Directory**: [codomyrmex](../README.md)
- **Project Root**: ../../../README.md

## Related Documents

- **Agents**: [AGENTS.md](AGENTS.md)
