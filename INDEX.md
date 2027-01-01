# Codomyrmex Project Index

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: July 2026

> [!TIP]
> Master index for the Codomyrmex project. Use this as the entry point for navigating the entire repository.

## Quick Access

| What You Need                    | Where to Go                                                                                                                                                                |
| :------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Run the CLI                      | `codomyrmex --help` → [cli/](src/codomyrmex/cli/)                                                                                                                          |
| Understand PAI integration       | [PAI.md](PAI.md) — algorithm phase ↔ module mapping                                                                                                                        |
| Browse top-level modules         | [src/codomyrmex/INDEX.md](src/codomyrmex/INDEX.md) — full module catalog by layer                                                                                          |
| MCP tool reference               | [Tool guide](docs/pai/tools-reference.md) and [source and runtime counts](docs/reference/inventory.md)                                                                     |
| Check system health              | `codomyrmex status` or `codomyrmex check`                                                                                                                                  |
| Run tests                        | `uv run pytest`                                                                                                                                                            |
| Install dependencies             | `uv sync`                                                                                                                                                                  |
| Trust PAI tools                  | `codomyrmex quick run /codomyrmexTrust`                                                                                                                                    |

## Repository inventory

The [inventory](docs/reference/inventory.md) records top-level packages,
production decorators, runtime MCP tools, test collection and workflow counts.
To reproduce the figures with the complete locked dependency profile, run
`uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --manifest --pytest`.

See [pyproject.toml](pyproject.toml) for the package version, the
[tool reference](docs/pai/tools-reference.md) for resources and prompts,
and [AGENTS.md](AGENTS.md) for the RASP gap report.

## Module Layer Browser

| Layer           | Key Modules                                                                               | Entry Point                                        |
| :-------------- | :---------------------------------------------------------------------------------------- | :------------------------------------------------- |
| **Foundation**  | `logging_monitoring`, `model_context_protocol`, `environment_setup`, `terminal_interface` | [Foundation →](src/codomyrmex/logging_monitoring/) |
| **Core**        | `agents`, `git_operations`, `coding`, `search`, `llm`, `static_analysis`, `performance`   | [Core →](src/codomyrmex/agents/)                   |
| **Service**     | `ci_cd_automation`, `orchestrator`, `api`, `cloud`, `documentation`, `containerization`   | [Service →](src/codomyrmex/ci_cd_automation/)      |
| **Specialized** | `agentic_memory`, `formal_verification`, `collaboration`, `crypto`, `events`, `release`   | [Specialized →](src/codomyrmex/agentic_memory/)    |

Full module catalog with layer assignments: [src/codomyrmex/INDEX.md](src/codomyrmex/INDEX.md)

## Project Structure

### Key Documentation

| Document                                 | Purpose                                    |
| :--------------------------------------- | :----------------------------------------- |
| [README.md](README.md)                   | Project overview, installation, quickstart |
| [SPEC.md](SPEC.md)                       | Project-level functional specification     |
| [AGENTS.md](AGENTS.md)                   | Agent coordination & capabilities          |
| [PAI.md](PAI.md)                         | Personal AI Infrastructure bridge          |
| [CHANGELOG.md](CHANGELOG.md)             | Version history                            |
| [TODO.md](TODO.md)                       | Future features & improvements             |
| [CONTRIBUTING.md](CONTRIBUTING.md)       | Contribution guidelines                    |
| [SECURITY.md](SECURITY.md)               | Security policy                            |
| [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | Community standards                        |
| [CLAUDE.md](CLAUDE.md)                   | Claude Code integration notes              |

### Source Code

| Directory                                  | Description                                              |
| :----------------------------------------- | :------------------------------------------------------- |
| [src/](src/INDEX.md)                       | Source root — namespace package                          |
| [src/codomyrmex/](src/codomyrmex/INDEX.md) | Main package — top-level modules across 4 layers         |

### Infrastructure

| Directory            | Description                        |
| :------------------- | :--------------------------------- |
| [config/](config/)   | Configuration files (YAML, TOML)   |
| [docs/](docs/)       | Generated & authored documentation |
| [scripts/](scripts/) | Utility & automation scripts       |
| [.github/](.github/) | GitHub Actions CI/CD workflows     |

### Development

| Directory                                             | Description                                                  |
| :---------------------------------------------------- | :----------------------------------------------------------- |
| [projects/](projects/)                                | Sub-projects & reference implementations                     |
| [plugin_system](docs/modules/plugin_system/README.md) | Plugin registry and loading (`src/codomyrmex/plugin_system`) |
| [examples/](examples/)                                | Top-level examples                                           |

### Build & Test

| File                             | Purpose                                                                                                |
| :------------------------------- | :----------------------------------------------------------------------------------------------------- |
| [pyproject.toml](pyproject.toml) | Python project config (uv/pip), pytest and coverage (`[tool.pytest.ini_options]`, `[tool.coverage.*]`) |
| [Makefile](Makefile)             | Primary dev tasks (`make test`, `make lint`, …)                                                        |
| [justfile](justfile)             | Optional [`just`](https://github.com/casey/just) recipes mirroring common Makefile targets             |
| [index.html](index.html)         | Root redirect to `/output/website/index.html` for static hosting / GitHub Pages entry                  |
| [uv.lock](uv.lock)               | Dependency lock file                                                                                   |

## Index Hierarchy

```text
INDEX.md                           ← You are here
├── src/INDEX.md                   ← Source directory index
│   └── src/codomyrmex/INDEX.md    ← Module catalog by layer
└── docs/                          ← Documentation site
```

## Navigation

- **📂 Source Index**: [src/INDEX.md](src/INDEX.md)
- **📦 Package Index**: [src/codomyrmex/INDEX.md](src/codomyrmex/INDEX.md)
- **📖 README**: [README.md](README.md)
- **🤖 PAI Bridge**: [PAI.md](PAI.md)
