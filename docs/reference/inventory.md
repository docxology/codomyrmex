# Repository inventory (metrics)

Single source of truth for counts used in documentation and marketing copy. **Refresh** after large changes to modules, tools, documentation, or tests. Values below are a measured snapshot, not a timeless project invariant.

**Last updated:** 2026-12-02

Counts were refreshed on macOS arm64 with Python 3.11.18 using the locked
complete `--all-extras --group docs --dev` dependency profile. Relative to the
2026-11-04 snapshot, this adds 201 collected tests (including rollback revision
binding, Hermes zero-mock boundary, droid Ollama generator, red-phase scaffold,
Git chart sample isolation, pipeline monitor/MCP, and docs-audit tests) and
three Markdown documents under `docs/verification/`. These are local inventory
and collection measurements; test execution results are reported separately.
Collection counts can differ on other platforms.

Historical context: the 2026-10-18 snapshot added 90 MLX cache regression and
profiling tests and one Markdown document relative to its predecessor.

## Definitions

| Term | Meaning |
| --- | --- |
| **Top-level modules** | Directories under `src/codomyrmex/` that contain `__init__.py`, excluding `tests/`. Each is one Codomyrmex package surface. |
| **Agent packages** | Direct child directories of `src/codomyrmex/agents/` with `__init__.py` (excluding `__pycache__`). Documented under `docs/agents/`; **`docs/agents/rules/`** is docs-only. **40** packages (41 child directories including the `open_gauss` submodule, which intentionally has no `__init__.py`). |
| **`@mcp_tool` count** | Physical lines starting with `@mcp_tool` in `.py` files under `src/codomyrmex/`, excluding paths containing `tests/`. Matches `uv run python scripts/doc_inventory.py`. |
| **`mcp_tools.py` files** | Files named `mcp_tools.py` under `src/codomyrmex/`, excluding `*/tests/*`. |
| **Runtime MCP tools** | Tool entries in the generated PAI runtime manifest. This can differ from the raw decorator-line count or standalone launcher profile when decorators share wrappers, aliases, built-in registrations, or optional dependencies. |
| **Collected tests** | Items reported by `uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --pytest` when collection completes without errors. Collection varies with the installed dependency profile. |

Hermes exposes a **separate** MCP surface (CLI + integration tools). See [docs/agents/hermes/codomyrmex_integration.md](../agents/hermes/codomyrmex_integration.md) for Hermes-specific counts.

## Current values

| Metric | Value (as of last update) |
| --- | --- |
| Top-level modules | 132 |
| Agent packages (`src/codomyrmex/agents/`) | 40 |
| `mcp_tools.py` files (non-test) | 154 |
| Runtime MCP tools | 622 (PAI merged manifest in the complete locked dependency profile; other launcher profiles are enumerated at startup) |
| Production `@mcp_tool` decorators | 632 |
| Pytest tests collected | 37,449 (`uv run --locked --all-extras --group docs python scripts/doc_inventory.py --manifest --pytest`; collection completed without errors) |
| GitHub Actions workflow files (`.github/workflows/*.yml`) | 37 |
| Markdown files under `docs/` | 1,221 (`find docs -name '*.md' -type f \| wc -l`) |

## Reproduce

From the repository root:

```bash
# Synchronize the complete locked dependency profile used for this snapshot
uv sync --locked --all-groups --all-extras

# All metrics in one place (includes `.github/workflows` *.yml count)
uv run --locked --all-groups --all-extras python scripts/doc_inventory.py

# Include the imported PAI runtime manifest and pytest collection counts
uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --manifest --pytest

# Or manually:
# rg '^@mcp_tool' src/codomyrmex --glob '*.py' --no-ignore | grep -v '/tests/' | wc -l
find src/codomyrmex -name 'mcp_tools.py' -not -path '*/tests/*' | wc -l
uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --pytest
find docs -name '*.md' -type f | wc -l
```

The script's unqualified output is the authoritative fast inventory; `--pytest` and
`--manifest` add slower runtime-derived measurements. Update this snapshot only after
running the corresponding command in the same checkout and recording the measurement
date above. Historical documents may retain older values when they describe a past
release; active contract documents should link here instead of copying unqualified
counts.

Top-level module count (Python):

```python
import os
root = "src/codomyrmex"
skip = {"tests", "__pycache__"}
mods = [
    d for d in os.listdir(root)
    if os.path.isdir(os.path.join(root, d))
    and d not in skip
    and os.path.isfile(os.path.join(root, d, "__init__.py"))
]
print(len(mods))
```

## Signposting

- [Reference index](README.md)
- [RASP gap report](../plans/agents-readme-gap-report.md) — `uv run python scripts/rasp_gap_report.py`
- [MCP tool spec coverage](mcp-tool-spec-coverage.md) — sibling `MCP_TOOL_SPECIFICATION.md` audit (`scripts/mcp_spec_gap.py`)
- [Documentation guidelines](../development/documentation.md) — Mermaid and maintenance scripts
