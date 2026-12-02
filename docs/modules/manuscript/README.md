# manuscript

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: December 2026

## Overview

Reader-facing module guide for [`src/codomyrmex/manuscript/`](../../../src/codomyrmex/manuscript/README.md), the Python producer package that computes manuscript token variables (`compute_variables()`, `inject_manuscript_variables()`, `validate_variable_contract()`), audits bibliography records (`bibliography.py`), and generates publication figures (`figures/orchestrator.py` and per-figure modules under `figures/`) for the Codomyrmex technical report.

This directory is a module documentation mirror, not the authored paper source (`docs/manuscript/`), not generated output (`output/` or `site/`), and not the separate local graph verification fixture (`docs/verification/`).

## Manuscript Surface Ownership

| Surface | Role and boundary |
| :--- | :--- |
| [`docs/manuscript/`](../../manuscript/README.md) | Authored Pandoc manuscript source (`00_00_cover.md`–`99_references.md`), [`config.yaml`](../../manuscript/config.yaml), `claim_ledger.yaml`, `layer_contract.yaml`, `preamble.md`, `references.bib`, `manuscript.css`, and checked-in signpost `docs/manuscript/technical-report.html`. Excluded from direct MkDocs page rendering (`mkdocs.yml`). |
| `docs/modules/manuscript/` (this directory) | Reader-oriented module guide (`README.md`, `AGENTS.md`, `SPEC.md`) mirroring `src/codomyrmex/manuscript/`. |
| [`src/codomyrmex/manuscript/`](../../../src/codomyrmex/manuscript/README.md), `scripts/*manuscript*.py`, and [`tests/unit/manuscript/`](../../../tests/unit/manuscript/README.md) | Authoritative Python producer package, thin CLI entry points (`scripts/z_generate_manuscript_variables.py`, `scripts/generate_manuscript_figures.py`, `scripts/compile_manuscript.py`, `scripts/validate_manuscript_contract.py`, `scripts/validate_manuscript_integrity.py`), and unit/consistency tests (including [`tests/unit/colony_kernel/test_manuscript_consistency.py`](../../../tests/unit/colony_kernel/test_manuscript_consistency.py)). |
| `src/codomyrmex/documentation/docs/modules/manuscript/` | Package-local Docusaurus/aggregated copy inside [`src/codomyrmex/documentation/`](../../../src/codomyrmex/documentation/README.md), consumed by the Docusaurus site build in [`.github/workflows/documentation.yml`](../../../.github/workflows/documentation.yml); not an independent editorial source. |
| `output/` and `site/` | Generated build artifacts and receipts (`output/manuscript/`, `output/data/manuscript_variables.json`, `output/data/manuscript_variable_manifest.json`, `output/figures/`, `output/paper.html`, rendered PDFs, PDF/UA-2 receipts, and `site/manuscript/technical-report.html`). Regenerate via scripts; never edit as source. |
| [`docs/verification/`](../../verification/README.md) ([SPEC](../../verification/SPEC.md)) | Separate local dependency-ordering verification fixture for [`src/codomyrmex/utils/graph.py`](../../../src/codomyrmex/utils/graph.py) using a fictional publishing checklist (`tests/unit/utils/test_graph.py` and `docs/verification/replay.py`), rendered in a disposable project via a separately pinned external `docxology/template` checkout. |

## Native Reader Site vs. Pinned External Proofs

- **Native reader documentation sites**: `docs/` is validated by `make docs-check` and built strictly by MkDocs (`NO_MKDOCS_2_WARNING=1 uv run --locked --group docs mkdocs build --strict`, also run as a non-publishing release check in [`.github/workflows/docs-deploy.yml`](../../../.github/workflows/docs-deploy.yml)). During strict MkDocs builds, `scripts/documentation/mkdocs_hooks.py` validates `output/paper.html` and installs it at `site/manuscript/technical-report.html` while keeping raw Pandoc sources excluded. The published GitHub Pages site is built separately from the package-local Docusaurus project under `src/codomyrmex/documentation/` by [`.github/workflows/documentation.yml`](../../../.github/workflows/documentation.yml).
- **Codomyrmex paper hydration and pinned template boundary**: [`docs/manuscript/config.yaml`](../../manuscript/config.yaml) pins a `docxology/template` revision and hydration entrypoint (`infrastructure.rendering.manuscript_injection.write_resolved_manuscript_tree`). When an adjacent clean checkout matches that pinned revision, hydration calls it; in standalone clones without that checkout, `inject_manuscript_variables()` uses the project-local strict renderer and records the fallback explicitly rather than claiming canonical template execution.
- **Separate local graph verification proof**: [`docs/verification/README.md`](../../verification/README.md) documents an isolated detached-worktree replay that checks only `src/codomyrmex/utils/graph.py` and renders its own disposable manuscript through its own pinned external `docxology/template` checkout. It neither builds nor substitutes for the native reader site or the Codomyrmex technical report.

## Setup, Build, and Validation

From the repository root (see [environment setup](../../development/environment-setup.md), [documentation maintenance](../../development/documentation.md), and the [authored manuscript build guide](../../manuscript/README.md)):

```bash
# Install the locked docs dependency group (MkDocs + barcode/QR helpers)
uv sync --locked --group docs

# Run producer unit and claim-consistency checks
uv run --locked pytest tests/unit/manuscript/ tests/unit/colony_kernel/test_manuscript_consistency.py -q
uv run --locked ruff check src/codomyrmex/manuscript
uv run --locked ty check --output-format concise src/codomyrmex/manuscript

# Hydrate variables, validate token contract, generate figures, and run integrity check
uv run --locked --group docs python scripts/z_generate_manuscript_variables.py
uv run --locked --group docs python scripts/validate_manuscript_contract.py
uv run --locked --group docs python scripts/generate_manuscript_figures.py
make manuscript-check

# After rendering HTML and tagged PDF/UA-2 (commands in docs/manuscript/README.md)
make manuscript-pdf-check

# Run repository documentation checks including strict MkDocs build
make docs-check
```

## Directory Contents

- `README.md` - Module overview
- `AGENTS.md` - Agent guidance and operating contracts
- `SPEC.md` - Functional specification

## Navigation

- **Source Package**: [`../../../src/codomyrmex/manuscript/README.md`](../../../src/codomyrmex/manuscript/README.md)
- **Authored Manuscript Source**: [`../../manuscript/README.md`](../../manuscript/README.md)
- **Unit Tests**: [`../../../tests/unit/manuscript/README.md`](../../../tests/unit/manuscript/README.md)
- **Documentation Maintenance**: [`../../development/documentation.md`](../../development/documentation.md)
- **Local Graph Verification**: [`../../verification/README.md`](../../verification/README.md)
- **Package-Local Docusaurus Project**: [`../../../src/codomyrmex/documentation/README.md`](../../../src/codomyrmex/documentation/README.md)
- **Parent Directory**: [modules](../README.md)
- **Project Root**: [`../../../README.md`](../../../README.md)
