# Codomyrmex — The Artificial Ecology Manuscript

**Status**: Active. Version and publication date are injected from `config.yaml`.

This manuscript presents **Codomyrmex**, an agentic software-development framework that models an AI-agent collective as an artificial ecology. Its Colony Control Plane records caller-reported consequences, maintains a process-local signal field, computes deterministic trust and role labels, nominates pruning candidates, and returns EXECUTE/HOLD/REFUSE gate decisions. The central checked contract is deliberately narrow: reported FAILURE at one location contributes to `max(RISK, FAILURE)`, lowering an otherwise identical same-target proposal while leaving an unrelated target unchanged. The ordinary MCP outcome path remains caller-reported and unattested; optional and required `ColonyKernel` modes add a signed, hash-linked local lifecycle ledger. That ledger does not independently observe external actuation. Complete restart persistence, external effectiveness, and production safety therefore remain open. Numeric claims, generated images, captions, text alternatives, extended descriptions, and bibliography-audit results are rebuilt from the evaluated snapshot.

## Navigation

- **Agent Guide**: [AGENTS.md](AGENTS.md)
- **Syntax Reference**: [SYNTAX.md](SYNTAX.md)
- **Configuration**: [config.yaml](config.yaml)
- **Claim Ledger**: [claim_ledger.yaml](claim_ledger.yaml)
- **Generated Semantic Report**: [technical-report.html](technical-report.html)
- **Colony Kernel Specification**: [../modules/colony_kernel/SPEC.md](../modules/colony_kernel/SPEC.md)

## Manuscript Structure

The `docs/manuscript/` directory contains the authored Markdown files. `scripts/compile_manuscript.py` uses them to build the PDF and HTML:

- `00_00_cover.md` — Cover page source; renders cover art, automatic date, ORCID, DOI status, repository, and version metadata.
- `00_01_contents.md` — Generated under `output/manuscript/` by `scripts/compile_manuscript.py`; PDF uses LaTeX `\tableofcontents`, HTML uses `nav#TOC`.
- `00_abstract.md` — Abstract; build variables and CSV-backed prose injected by `z_generate_manuscript_variables.py`.
- `01_introduction.md` — Ecology thesis, Colony Control Plane overview, and gate scoring model introduction.
- `02_methodology.md` — Colony Kernel architecture in full: stigmergic pheromone protocol, trust lifecycle, falsification algorithm, pruning daemon.
- `02_theory.md` — Formal properties of the pheromone field, gate, trust process, privacy boundary, and boundedness results.
- `03_results.md` — Executed quality gates, deterministic paired fixtures, and formula-derived policy behavior; no external benchmark result.
- `04_conclusion.md` — Summary of the colony thesis, architectural commitments, and open falsification criteria.
- `05_experimental_setup.md` — Proposed external evaluation protocol separated from the live release configuration.
- `06_reproducibility.md` — Reproduction commands, generated evidence, and explicit limits of the configuration/artifact chain.
- `07_scope_and_related_work.md` — Bounded positioning against agentic software engineering, stigmergy, computational trust, capability security, runtime assurance, and external benchmarks.
- `08_active_inference.md` — A bounded Active Inference interpretation that distinguishes structural analogy from implemented Bayesian inference.
- `09_research_roadmap.md` — Evidence-bound research milestones, promotion rules, and reproducibility requirements.
- `10_formalism_code_crosswalk.md` — Methods for translating formal objects into code anchors, evidence, and bounded claims.
- `11_supplemental_notation.md` — Authoritative notation glossary for equations, Active Inference vocabulary, and paired statistics.
- `90_appendix_design_rationale.md` — Design decisions, alternatives, trade-offs, and calibration limits.
- `98_acknowledgements.md` — Unnumbered, configuration-injected contributor credit.
- `99_references.md` — Minimal bibliography anchor; rendered entries come from `references.bib` through Pandoc citeproc.

The renderer requires `pandoc-crossref` and Pandoc citeproc. Cross-reference labels (`sec`, `fig`, `tbl`, `eq`) are resolved before citations, and citations/cross-references are linked in both PDF and HTML outputs. Citation syntax guidance lives in [SYNTAX.md](SYNTAX.md), not in the rendered paper.

The online bibliography audit is source-bound and fail-closed. DOI records are
checked through Crossref; arXiv and official URLs are resolved directly; and ISBN
records first use the exact Open Library edition endpoint. If that endpoint is
temporarily unavailable, the audit retries the documented Open Library search API
and then the public Google Books feed, accepting a fallback only when the returned
record contains the requested ISBN itself. A title search or a reachable landing
page without the identifier is not treated as a resolved citation. The audit receipt
records the selected resolution source and any access limitation.

The numbered Markdown files and `preamble.md` are Pandoc inputs, not MkDocs
pages, so `mkdocs.yml` excludes them from site rendering. A strict site build
requires `output/paper.html`, validates its semantic figure relationships, and
installs that generated artifact at
`site/manuscript/technical-report.html`. The checked-in
`docs/manuscript/technical-report.html` is a signpost for the generated report.

## Architecture

The Colony Control Plane is the centerpiece: operational components coordinated by `ColonyKernel` and exposed through the generated MCP inventory. The components exchange typed objects from `models.py`; selected modules also call one another through explicit integration paths.

```mermaid
graph LR
    classDef kernel fill:#0f172a,stroke:#334155,color:#f8fafc;
    classDef subsystem fill:#1e3a8a,stroke:#334155,color:#f8fafc;
    classDef worker fill:#14532d,stroke:#334155,color:#f8fafc;
    classDef config fill:#7c2d12,stroke:#334155,color:#f8fafc;
    classDef mcp fill:#581c87,stroke:#334155,color:#f8fafc;

    CK["ColonyKernel\n(top-level API)"]:::kernel
    PS["PheromoneStore\n(stigmergic signals)"]:::subsystem
    AG["ActuationGate\n(EXECUTE / HOLD / REFUSE)"]:::subsystem
    CM["ConsequenceMemory\n(SQLite; in-memory by default)"]:::subsystem
    RA["RoleAdapter\n(role labels)"]:::subsystem
    FW["FalsificationWorker\n(adversarial pre-check)"]:::worker
    PD["PruningDaemon\n(colony self-contraction)"]:::worker
    MCP["MCP Tools\n(generated inventory)"]:::mcp
    CFG["config/colony_kernel/*.yaml\n(gate thresholds · trust floors)"]:::config

    CK <--> PS
    CK <--> AG
    CK <--> CM
    CK <--> RA
    FW --> AG
    PD --> PS
    CK --> MCP
    CFG --> CK
```

## Quick Start

```bash
# From repository root

# 1. Hydrate manuscript variables from live build artifacts
uv run --locked --group docs python scripts/z_generate_manuscript_variables.py

# 2. Generate the provenance-stamped visual assets
uv run --locked --group docs python scripts/generate_manuscript_figures.py

# 3. Render linked HTML, content PDF, visible bookends, and final PDF
uv run --locked --group docs python scripts/compile_manuscript.py \
  --manuscript-dir output/manuscript --output-dir output \
  --pdf --bookends --pdf-engine lualatex --pdf-standard ua-2 --skip-generate

# 4. Verify source, bibliography, figure, claim-ledger, HTML, and PDF integrity
uv run --locked --group docs python scripts/validate_manuscript_integrity.py \
  --require-rendered --online-bibliography
```

The locked `docs` dependency group includes the QR and Code128 helpers used by the
source-bound transmission manifest/bookend stage, so generation does not silently
skip the integrity strip.

When `--pdf-standard` is not `none`, the compiler requires `qpdf`, `pdfinfo`, and
`verapdf`: it fails if `pdfinfo` does not report `Tagged: yes` and `Suspects: no`, or
if the matching veraPDF profile (for example `ua2`) is not compliant. The validation
receipts preserve the exact profile, parsed tagging fields, validator output, and
overall pass state. A passing PDF/UA receipt is conformance evidence for that rendered
artifact, not a guarantee of universal assistive-technology, display, print, or reader
usability. When the installed veraPDF launcher uses a recent JVM, the compiler also
passes the launcher’s final-field compatibility option so a known JVM runtime warning
does not obscure the validator result; the raw validator stdout/stderr remain in the
receipt.

## CI Offline Validation and Rerender-Input Handoff

The `offline-research` job in [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) runs offline research, hydrates manuscript variables, generates the native PNG figures, checks the hydrated snapshot with `scripts/compile_manuscript.py --check --skip-generate`, and runs `scripts/validate_manuscript_integrity.py --write-bibliography-audit` (capturing its machine-readable JSON output at `output/validation/offline-manuscript-integrity.json`).

The job separates diagnostic outputs from the verified rerender-input handoff:

- `offline-research-artifacts` (uploaded with `if: always()`): preserves offline research outputs (`output/research/**`), `output/data/manuscript_variable_manifest.json`, `output/figures/figure_registry.json`, and `output/validation/offline-manuscript-integrity.json` (when emitted) for inspection on both passing and failing runs. A partial upload from a failed job is diagnostic evidence only, not a verified rerender bundle.
- `manuscript-rerender-inputs` (uploaded only with `if: success()`, fail-closed via `if-no-files-found: error` after verifying every required input class is non-empty): retains a bounded, verified pre-render input set under `output/`:
  - `output/research/colony_kernel_offline.json` (claim ledger evidence)
  - `output/data/colony_kernel_coverage.json` and `output/data/colony_kernel_replay.json` (claim ledger and paired-replay evidence)
  - `output/data/bibliography_audit.json` (offline bibliography inventory receipt)
  - `output/data/manuscript_variables.json`, `output/data/manuscript_variable_manifest.json`, and `output/data/manuscript_variable_registry.json` (value-bearing snapshot, contract manifest, and typed variable registry)
  - `output/manuscript/[0-9]*.md`, `output/manuscript/preamble.md`, `output/manuscript/config.yaml`, and `output/manuscript/*.bib` (hydrated sections, LaTeX preamble, config, and bibliography)
  - `output/figures/figure_registry.json` and `output/figures/*.png` (registered native PNG bytes and schema-v4 registry)
  - `output/validation/offline-manuscript-integrity.json` (passing offline integrity report with `"status": "valid"`)

Because `actions/upload-artifact` strips the shared leading `output/` directory when all selected paths live under `output/`, the archive entries are rooted at `data/`, `figures/`, `manuscript/`, `research/`, and `validation/`. Extract the archive into `<repo-root>/output` on a clean checkout of the **exact Git commit SHA** recorded in `REPRO_GIT_COMMIT` inside `output/data/manuscript_variables.json` (and matching the workflow run head SHA), then run all consumer commands from `<repo-root>`:

```bash
# From a clean checkout at the exact workflow run commit SHA (<repo-root>)
gh run download <run-id> --name manuscript-rerender-inputs --dir output

# Verify the extracted offline snapshot against this checkout before rendering
uv run --locked --group docs python scripts/compile_manuscript.py --check --skip-generate
uv run --locked --group docs python scripts/validate_manuscript_integrity.py

# Render semantic HTML, content PDF, visible bookends, and final PDF using the extracted inputs
uv run --locked --group docs python scripts/compile_manuscript.py \
  --manuscript-dir output/manuscript --output-dir output \
  --pdf --bookends --pdf-engine lualatex --pdf-standard ua-2 --skip-generate

# Validate the rendered HTML/PDF outputs, tagging, veraPDF receipts, and online bibliography
uv run --locked --group docs python scripts/validate_manuscript_integrity.py \
  --require-rendered --online-bibliography
```

### Scope and Remaining Render Acceptance Conditions

Retaining `manuscript-rerender-inputs` fixes future CI handoff of validated pre-render inputs only; it does **not** render HTML or PDF in CI, does **not** recover historical inputs from earlier CI runs, and does **not** by itself complete manuscript standardization or publication acceptance:

- **Rendered HTML/PDF proof remains required:** A fresh render with Pandoc, `pandoc-crossref`, `lualatex`, `qpdf`, `pdfinfo`, `pdftotext`, and `verapdf` is still needed to produce `output/paper.html`, `output/paper-content.pdf`, `output/paper.pdf`, `output/reports/{manuscript_composition,artifact_manifest,rendered_provenance}.json`, and `output/validation/{paper-content-pdf-validation,paper-pdf-validation,content-identity}.json`, followed by passing `validate_manuscript_integrity.py --require-rendered --online-bibliography`.
- **Standalone native vs. pinned template proof:** Standalone CI runs without an adjacent `docxology/template` checkout record `REPRO_TEMPLATE_HYDRATION_MODE=project-local-strict-successor` in `output/data/manuscript_variables.json`. That mode is sufficient for native standalone rendering (`compile_manuscript.py --skip-generate` and `validate_manuscript_integrity.py --require-rendered`), but `--require-source-current` fails closed unless hydration ran in `canonical-pinned` mode against a clean checkout of the pinned `template.revision` in [`config.yaml`](config.yaml) (for example via `TEMPLATE_REPO_ROOT=<clean-template-checkout>`), and a source-current release bundle exists under `output/release/codomyrmex-<version>/`. Canonical template-runner acceptance additionally requires exercising the pinned `docxology/template` checkout render and validation stages against this repository's canonical `docs/manuscript/` source.

## AI Agent Directives

If you are an AI agent operating in this repository, you **MUST** read [`AGENTS.md`](../../AGENTS.md) before executing any code modifications. It defines the zero-mock testing constraints, three-tree mirror invariant, infrastructure coupling rules, and the RASP documentation standard (README, AGENTS, SPEC, PAI) that governs every module.

## See Also

- [`../../AGENTS.md`](../../AGENTS.md) — Full pipeline semantics, validation rules, and troubleshooting index.
- [`../../README.md`](../../README.md) — Project overview, architecture diagram, and contributor links.
- [`../modules/colony_kernel/SPEC.md`](../modules/colony_kernel/SPEC.md) — Colony Kernel formal specification.
- [`config.yaml`](config.yaml) — Manuscript metadata: title, authors, keywords, DOI.
- [`claim_ledger.yaml`](claim_ledger.yaml) — Machine-readable classification of active claims, evidence, and boundaries.
- [`manuscript.css`](manuscript.css) — HTML rendering style, including the red hyperlink contract shared with the PDF preamble.
- [`layer_contract.yaml`](layer_contract.yaml) — Subsystem interface contracts enforced at compose time.
- [`SYNTAX.md`](SYNTAX.md) — Codomyrmex manuscript syntax, labels, generated variables, and rendering conventions.

## Repository-standard render path

`docs/manuscript/config.yaml` lists the canonical ordered section `files` for the docxology public-repository standard. Validate and render an offline Markdown/HTML edition with `python scripts/render_manuscript.py --root . --validate-only` and `python scripts/render_manuscript.py --root . --formats md,html`; rendered output and `render_manifest.json` go to `output/manuscript/` and are regenerable.
The manuscript has 22 section sources containing `{{TOKEN}}` markers hydrated by `scripts/z_generate_manuscript_variables.py` (with the pinned template revision contract in `docs/manuscript/config.yaml`); `config.yaml` lists the token-free hydrated sections under `docs/manuscript/resolved/` for the standard renderer.

