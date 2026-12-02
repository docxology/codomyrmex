# Codomyrmex

**A Modular, Extensible Coding Workspace** — v1.3.0

Welcome to the Codomyrmex documentation. This site covers architecture, setup, tutorials,
API reference, and development guides for the modular Python packages under
`src/codomyrmex/` and agent integrations under `src/codomyrmex/agents/` (documented under
[agents/](agents/)). Measured workspace totals live in
[reference/inventory.md](reference/inventory.md) rather than being duplicated in prose.
Quality, coverage, and verification claims are scoped to the specific gate, dependency
profile, and evidence surface named by each page; historical release notes keep their
original point-in-time measurements.

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: December 2026

## Quick Start

```bash
# Clone and install
git clone https://github.com/docxology/codomyrmex.git
cd codomyrmex
uv sync

# Run tests
uv run --locked pytest tests/ -x -q

# Check code quality and documentation contracts
uv run --locked ruff check src/
uv run --locked ty check --output-format concise src/ scripts/ tests/
make docs-check
uv build

# Or use justfile
just test
just check
just docs-build
just build
```

See [getting-started/setup.md](getting-started/setup.md),
[development/environment-setup.md](development/environment-setup.md),
[development/testing-strategy.md](development/testing-strategy.md), and
[development/documentation.md](development/documentation.md) for full setup, build, and
validation details.

## Key Features

- **Modular packages** under `src/codomyrmex/` — AI agents, code analysis, security, cloud, documentation, manuscript tooling, and more (dated totals in [reference/inventory.md](reference/inventory.md))
- **MCP tool integrations** — `@mcp_tool` decorator counts and merged PAI runtime manifest entries are measured separately in [reference/inventory.md](reference/inventory.md) (refresh via `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --manifest`)
- **Agent integration packages** — Claude, Gemini, Jules, Hermes, Codex, and additional integrations under `src/codomyrmex/agents/` (see [agents/](agents/) and [reference/inventory.md](reference/inventory.md))
- **Zero-Mock testing & collection limits** — active tests prioritize real functional verification; collected test totals vary by dependency profile and platform and are tracked as dated snapshots in [reference/inventory.md](reference/inventory.md) via `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --pytest`. Collection counts are not execution pass counts (see [development/testing-strategy.md](development/testing-strategy.md))
- **PAI integration** — Personal AI bridge with browser dashboard and WebSocket updates (see [PAI_DASHBOARD.md](PAI_DASHBOARD.md) and [pai/](pai/))
- **Lint / types** — run `uv run --locked ruff check .` and `uv run --locked ty check --output-format concise src/ scripts/ tests/` for current output; thresholds live in `pyproject.toml`
- **Coverage gate** — configured in `pyproject.toml`; run `uv run --locked pytest --cov=src/codomyrmex` for measured coverage

## Documentation, Manuscript, and Verification Surfaces

- **Native reader documentation sites**: `docs/` is validated by `make docs-check` (`NO_MKDOCS_2_WARNING=1 uv run --locked --group docs mkdocs build --strict`) and checked on release tags by the non-publishing [`.github/workflows/docs-deploy.yml`](../.github/workflows/docs-deploy.yml). The published GitHub Pages site is built from the package-local Docusaurus project under [`src/codomyrmex/documentation/`](../src/codomyrmex/documentation/README.md) by [`.github/workflows/documentation.yml`](../.github/workflows/documentation.yml). See [development/documentation.md](development/documentation.md).
- **Codomyrmex technical report**: authored Pandoc sources live in [manuscript/README.md](manuscript/README.md), while the Python token/bibliography/figure producer guide lives in [modules/manuscript/README.md](modules/manuscript/README.md). Validate separately with `make manuscript-check` and `make manuscript-pdf-check`.
- **Separate local graph verification**: [verification/README.md](verification/README.md) checks only `src/codomyrmex/utils/graph.py` with a fictional publishing checklist and documents a disposable proof rendered through a pinned external `docxology/template` checkout — independent of both the native reader site and the Codomyrmex technical report.

## Documentation Sections

| Section                                          | Description                                                                                |
| :----------------------------------------------- | :----------------------------------------------------------------------------------------- |
| [Getting Started](getting-started/quickstart.md) | Installation, setup, and tutorials                                                         |
| [Architecture](ARCHITECTURE.md)                  | System design and module layout                                                            |
| [Agent Integrations](agents/)                    | Agent integration packages under `src/codomyrmex/agents/`; Hermes includes [skill registry & MCP preload](agents/hermes/skills.md) |
| [Module Docs](modules/)                          | Per-module README, SPEC, and AGENTS mirrors for packages under `src/codomyrmex/` (measured counts in [reference/inventory.md](reference/inventory.md)) |
| [Reference](reference/)                          | API reference, CLI, changelog, [measured inventory](reference/inventory.md), troubleshooting |
| [Development](development/)                      | [Environment setup](development/environment-setup.md), [documentation maintenance](development/documentation.md), [testing strategy](development/testing-strategy.md), CI/CD, uv usage |
| [PAI](pai/)                                      | Personal AI infrastructure and dashboard                                                   |
| [Security](security/)                            | Security policy, threat model, trust governance                                            |
| [Integration](integration/)                      | CI/CD, cloud, database, monitoring patterns                                                |
| [Project Orchestration](project_orchestration/)  | Workflow coordination and dispatch                                                         |
| [AGI Theory](agi/)                               | Theoretical foundations and emergence models                                               |
| [Bio](bio/)                                      | Biological inspiration — myrmecology, swarm intelligence                                   |
| [Cognitive](cognitive/)                          | Active inference, cognitive modeling                                                       |
| [Examples](examples/)                            | Code examples and tutorials                                                                |
| [Skills](skills/)                                | Agent skill lifecycle and marketplace                                                      |
| [Manuscript](manuscript/README.md)               | Authored Pandoc technical report source, token hydration, and rendering pipeline           |
| [Manuscript Producer](modules/manuscript/README.md) | Reader guide for the `codomyrmex.manuscript` Python producer and figure generators      |
| [Verification](verification/README.md)           | Separate local graph-ordering verification fixture and pinned external template proof      |

## Navigation

- **Documentation Maintenance**: [development/documentation.md](development/documentation.md)
- **Authoritative Inventory**: [reference/inventory.md](reference/inventory.md)
- **Project Root**: [README.md](../README.md)
- **Root AGENTS.md**: [AGENTS.md](../AGENTS.md)
- **Source Code**: [src/codomyrmex/](../src/codomyrmex/)
