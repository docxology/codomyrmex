# CLI Reference

This reference covers common Codomyrmex command-line interface (CLI) commands and options.

## 📋 Overview

The Codomyrmex CLI provides convenient access to all major functionality through the `codomyrmex` command. The CLI is organized into logical subcommands for different operations.

### Installation Verification

`codomyrmex --version` prints the installed PEP 440 version without a tag
prefix and exits successfully. See [calendar versions](migration-guide.md).

```bash
# Check if CLI is properly installed
codomyrmex --version

# Get basic help
codomyrmex --help
```

## 🔧 Global Options

Pass these options before the command name:

```bash
--verbose      Enable verbose logging
--performance  Initialize performance monitoring when available
```

## 🧭 Command Reference

### `codomyrmex check`

Run environment validation checks.

```bash
codomyrmex check
```

### `codomyrmex info`

Display high-level project information.

```bash
codomyrmex info
```

### `codomyrmex modules`

List available modules and their summaries.

```bash
codomyrmex modules
```

### `codomyrmex status`

Show the system status dashboard.

```bash
codomyrmex status
codomyrmex --performance status
```

### `codomyrmex shell`

Launch the interactive Codomyrmex shell.

```bash
codomyrmex shell
```

### `codomyrmex workflow`

Manage orchestration workflows.

```bash
codomyrmex workflow list
codomyrmex workflow run <name> [--params JSON]
codomyrmex workflow create <name> [--template TEMPLATE]
```

Workflows live in `config/workflows/production/*.json` under the current
directory (see [config/workflows](../../config/workflows/README.md) for the
file format), so a workflow created by one command is listed and run by later
ones started in the same directory.

- `list` — show each workflow's step count, modules and definition file.
- `run` — run the workflow's steps through the task orchestrator and print each
  step's outcome. `--params` is a JSON object merged into every step's
  parameters.
- `create` — save a new workflow from a template: `basic` (default),
  `ai-analysis` or `build-and-test` (underscores are accepted). An existing
  workflow of the same name is not replaced; the name must be usable as a file
  name.

### `codomyrmex project`

Work with project definitions.

```bash
codomyrmex project list
codomyrmex project create <name> [--template TEMPLATE] [--description TEXT] [--path DIRECTORY]
```

- `create` — scaffold `./<name>/` (so the name must be a plain directory
  name) or `--path DIRECTORY` with `src/`, `tests/`,
  `config/`, `docs/` and generated README/AGENTS files, and save
  `project.json` in it. `--template` is a project type: `ai_analysis`
  (default), `web_application`, `data_pipeline`, `ml_model`, `documentation`,
  `research` or `custom`; hyphens are accepted.
- `list` — show the projects saved as `*/project.json` under the current
  directory. A project created with `--path` elsewhere is listed from its
  parent directory.

Workflow and project commands exit with status 1 when they report failures such
as an unknown template, an existing workflow or project, or a failed workflow step.

### `codomyrmex orchestration`

Inspect orchestration engine status.

```bash
codomyrmex orchestration status
codomyrmex orchestration health
```

### `codomyrmex ai`

Access AI-powered helpers.

```bash
codomyrmex ai generate <prompt> [--language LANG] [--provider PROVIDER]
codomyrmex ai refactor <file> <instruction>
```

- `generate` — produce code for the supplied prompt, optionally selecting language and provider.
- `refactor` — request AI-driven refactoring for the given file and instruction.

### `codomyrmex analyze`

Run analysis tasks.

```bash
codomyrmex analyze code [PATH] [--output DIRECTORY]
codomyrmex analyze git [--repo PATH] [--output DIRECTORY]
```

- `code` — run code-quality analysis for the specified path (default `.`), optionally writing reports to `--output`.
- `git` — analyze a repository (defaults to the current directory unless `--repo` is provided) and write the reports to `--output` (default `./git_analysis`).

### `codomyrmex build`

Execute build automation.

```bash
codomyrmex build project [--config FILE]
```

### `codomyrmex test`

```bash
codomyrmex test <module_name>
codomyrmex test [--coverage]
```

Run module tests from the repository root. Use a single package identifier
such as `concurrency`. Module tests run without coverage and time out after
120 seconds by default. Set `CODOMYRMEX_MODULE_TEST_TIMEOUT` to a positive
value in seconds to adjust the timeout, up to 900 seconds.

Omit the module name to run the full suite. `--coverage` applies to this
invocation. The full-suite shortcut discards pytest's exit status. Run
`uv run pytest` directly when CI or a script needs that status.

### `codomyrmex demo`

```bash
codomyrmex demo <module_name>
```

Run a demo for `data_visualization`, `ai_code_editing`, `code`, or
`git_operations`.

## Exit status

| Status | Meaning |
| --- | --- |
| 0 | The command returned `True`, `None`, or ordinary output, or explicitly returned 0. |
| 1 | The command returned `False` or an out-of-range integer, or the CLI caught an unexpected exception. This includes failed, missing, or timed-out module tests and unavailable demos. |
| 2 | Python Fire rejected the invocation, for example because a subcommand was unknown or a required argument was missing. |
| 130 | The CLI caught a keyboard interrupt. |

A command that explicitly returns an integer from 0 through 255 uses it
as the exit status.

---

**Version**: 0.1.0 |
**Last Updated**: Aligned with current CLI implementation |
**Support**: See [Troubleshooting Guide](troubleshooting.md) or [GitHub Issues](https://github.com/docxology/codomyrmex/issues)

## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../docs/README.md)
- **Home**: [Repository Root](../../README.md)
