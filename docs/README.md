# Codomyrmex Documentation

**Version**: v2026.12.0 | **Status**: Active | **Last Updated**: December 2026

## Overview

Repository-browser documentation index and MkDocs source tree for the Codomyrmex modular Python workspace. The [repository inventory](reference/inventory.md#current-values) gives the current top-level module, production decorator, and agent package counts. See the [agent package guides](agents/README.md) for individual integrations.

Volatile workspace counts (top-level modules, agent packages, `@mcp_tool` decorators, runtime MCP manifest entries, collected tests, workflows, and Markdown files) are maintained as dated snapshots in [reference/inventory.md](reference/inventory.md) rather than duplicated here; refresh them from the current checkout with `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py` (add `--manifest --pytest` for runtime manifest and pytest collection totals). Quality, coverage, and verification claims apply only to the specific gate, dependency profile, and evidence surface named by the referenced page; test collection counts are not execution pass counts, and historical release records keep their point-in-time figures.

Documentation, manuscript, and verification surfaces have distinct roles:

- **Native reader documentation sites**: `docs/` is validated by `make docs-check` and built strictly with MkDocs (including the non-publishing release check in [`.github/workflows/docs-deploy.yml`](../.github/workflows/docs-deploy.yml)). The live GitHub Pages site is built from the package-local Docusaurus project under [`src/codomyrmex/documentation/`](../src/codomyrmex/documentation/README.md) and published exclusively by [`.github/workflows/documentation.yml`](../.github/workflows/documentation.yml). See [development/documentation.md](development/documentation.md).
- **Codomyrmex technical report**: Authored Pandoc sources live in [manuscript/README.md](manuscript/README.md) (excluded from direct MkDocs page rendering), the Python token/bibliography/figure producer guide lives in [modules/manuscript/README.md](modules/manuscript/README.md), and generated artifacts land in `output/` and `site/manuscript/technical-report.html`.
- **Separate local graph verification**: [verification/README.md](verification/README.md) checks only [`src/codomyrmex/utils/graph.py`](../src/codomyrmex/utils/graph.py) with a fictional publishing checklist and documents a disposable manuscript proof rendered through a separately pinned external `docxology/template` checkout — independent of both the native reader site and the Codomyrmex technical report.

## Documentation Map

### Top-Level References

| Document | Description |
|:---|:---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | System architecture, layers, module graph |
| [DEPENDENCIES.md](DEPENDENCIES.md) | Dependency compatibility, version constraints |
| [PAI.md](PAI.md) | Personal AI Infrastructure documentation hub |
| [PAI_DASHBOARD.md](PAI_DASHBOARD.md) | Dashboard functionality matrix (Admin :8787, PM :8888) |
| [SPEC.md](SPEC.md) | Functional specification |
| [index.md](index.md) | Documentation site entry point |
| [reference/inventory.md](reference/inventory.md) | Dated repository inventory (modules, MCP tools, tests) — refresh via `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py` |

### Documentation Sections

Volatile counts (module totals, agent packages, MCP decorators/runtime tools, and test collection) are kept in [reference/inventory.md](reference/inventory.md) and refreshed with `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py` (`--manifest --pytest` for runtime and collection counts). The table below describes ownership instead of duplicating fast-drifting per-folder file counts.

| Section | Purpose | Ownership |
|:---|:---|:---|
| [agents/](agents/) | Agent package docs — Claude, Gemini, Jules, Hermes ([skill preload / registry](agents/hermes/skills.md)), and related integrations | Mirrors `src/codomyrmex/agents/` plus docs-only agent guidance |
| [agi/](agi/) | AGI theory, perspectives, emergence models | Narrative documentation |
| [bio/](bio/) | Biological simulation documentation | Narrative + module-adjacent guides |
| [cognitive/](cognitive/) | Cognitive architecture, Bayesian inference, active inference | Narrative + module-adjacent guides |
| [compliance/](compliance/) | Regulatory compliance, audit frameworks | Policy/reference documentation |
| [deployment/](deployment/) | Deployment guides, CI/CD, containerization | Operational documentation |
| [development/](development/) | Developer guides, environment setup, testing strategy | Contributor documentation |
| [examples/](examples/) | Executable examples and tutorials | Example walkthroughs |
| [getting-started/](getting-started/) | Quick start, installation, first steps | User onboarding |
| [integration/](integration/) | Cross-module integration patterns | Integration guidance |
| [manuscript/](manuscript/README.md) | Authored Pandoc technical report source and build guide | Authored sections, configuration, claim ledger, preamble, and bibliography (excluded from direct MkDocs rendering) |
| [modules/](modules/) | Module-level documentation for top-level packages under `src/codomyrmex/` (for example [modules/manuscript/README.md](modules/manuscript/README.md)) | Reader-oriented mirrors of `src/codomyrmex/`; see [modules/AGENTS.md](modules/AGENTS.md) |
| [pai/](pai/) | PAI infrastructure, dashboard, skills, memory | PAI guides and references |
| [plans/](plans/) | Project roadmap and release plans | Planning records |
| [project/](project/) | Project standards, contributing, architecture | Repository governance |
| [project_orchestration/](project_orchestration/) | Workflow orchestration, multi-agent coordination | Orchestration guides |
| [reference/](reference/) | API reference, CLI tools, configuration | Generated and curated references |
| [security/](security/) | Security policies, threat models, audit guides | Security documentation |
| [skills/](skills/) | Agent skill creation and management | Skill authoring/reference |
| [assets/](assets/) | Static assets (images, diagrams) | Documentation assets |
| [todo/](todo/README.md) | Per-module scope and backlog notes | Planning and scope tracking |
| [verification/](verification/README.md) | Local dependency-ordering verification fixture for `src/codomyrmex/utils/graph.py` | Standalone fixture and pinned external `docxology/template` proof |

## Authoritative Numbers

Volatile counts that appear in prose must be sourced from these files — never hard-coded:

| Metric | Authoritative source |
|:---|:---|
| Test count (colony_kernel scope) | `RESULT_TEST_COUNT` in `output/data/manuscript_variables.json` |
| Gate weights (budget/risk/trust/completeness) | `docs/manuscript/config.yaml` → `experiment.gate_score_weights` (0.30 / 0.30 / 0.25 / 0.15) |
| Colony kernel subsystems (8) | `src/codomyrmex/colony_kernel/*` standalone modules plus `kernel.py` coordinator — PheromoneStore, ResourceLedger, ActuationGate, ConsequenceMemory, RoleAdapter, PruningDaemon, FalsificationWorker, ColonyKernel |
| MCP tools (8) | `src/codomyrmex/colony_kernel/mcp_tools.py` |
| Falsification attack vector name | `CIRCULAR_ARCHITECTURE` (not `CIRCULAR_DEPS`) |
| Module, agent package, MCP, and file totals | [reference/inventory.md](reference/inventory.md) — refresh with `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py` |

Historical changelogs and release records retain their original point-in-time figures and are not overwritten when active inventory snapshots change.

## Quick Navigation

### For Users

- **Start Here**: [getting-started/quickstart.md](getting-started/quickstart.md)
- **Setup**: [getting-started/setup.md](getting-started/setup.md)
- **Architecture**: [ARCHITECTURE.md](ARCHITECTURE.md)
- **API Reference**: [reference/api.md](reference/api.md)
- **Examples**: [examples/](examples/)

### For Developers

- **Environment Setup**: [development/environment-setup.md](development/environment-setup.md)
- **Documentation Maintenance & Validation**: [development/documentation.md](development/documentation.md) — ownership boundaries, `make docs-check`, strict MkDocs build, and workflow roles
- **Testing Strategy**: [development/testing-strategy.md](development/testing-strategy.md)
- **Code Review & SARIF**: [development/code-review-and-sarif.md](development/code-review-and-sarif.md) — local `scripts/review/` helpers and Bandit SARIF triage
- **Contributing**: [project/contributing.md](project/contributing.md)

### Manuscript & Verification

- **Authored Technical Report**: [manuscript/README.md](manuscript/README.md) — Pandoc sources, rendering pipeline, and integrity checks
- **Manuscript Producer Module**: [modules/manuscript/README.md](modules/manuscript/README.md) — Python variables, bibliography, and figure generation surfaces
- **Local Graph Verification**: [verification/README.md](verification/README.md) — isolated graph-ordering fixture and pinned external `docxology/template` proof

### For Agents

- **Agent Coordination**: [AGENTS.md](AGENTS.md)
- **Agent Integrations**: [agents/](agents/)
- **PAI Infrastructure**: [pai/](pai/)
- **Module Documentation**: [modules/](modules/)

## Navigation

- **Project Root**: [README.md](../README.md)
- **Root AGENTS.md**: [AGENTS.md](../AGENTS.md)
- **Source Code**: [src/codomyrmex/](../src/codomyrmex/)

## Repository standard

- [Documentation index](documentation-index.md) — index of standard and existing documents
- [Repository standard](repository-standard.md) — the docxology public-repository standard
- [Verification](verification.md) — reproducible commands and evidence
- Guides: [getting started](guides/getting-started.md), [testing](guides/testing.md), [manuscript rendering](guides/manuscript-rendering.md), [versioning and releases](guides/versioning-and-releases.md)

