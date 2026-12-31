# Documentation maintenance

Codomyrmex documentation is maintained as a source-linked package surface, not
as an independent prose tree. Commands, interfaces, counts, and publication
claims must be verified against current source or generated receipts.

## Source ownership

| Surface | Owner and purpose |
| :--- | :--- |
| `README.md`, `AGENTS.md`, `SPEC.md` | Repository entry points and governing contracts |
| `docs/` | Canonical reader-facing guides and MkDocs sources |
| [`docs/manuscript/`](../manuscript/README.md) | Authored Pandoc technical-report source, configuration, claim ledger, preamble, and bibliography (excluded from direct MkDocs rendering) |
| `src/codomyrmex/<module>/` | Module-local API, MCP, PAI, security, and usage documentation (including [`src/codomyrmex/manuscript/`](../../src/codomyrmex/manuscript/README.md), the Python producer for manuscript variables, bibliography checks, and figures, tested under [`tests/unit/manuscript/`](../../tests/unit/manuscript/README.md)) |
| `docs/modules/<module>/` | Reader-oriented mirrors (for example [`docs/modules/manuscript/`](../modules/manuscript/README.md)); refresh only through the reviewed module-doc workflow |
| `scripts/documentation/` | Repository maintenance, auditing, and MkDocs hooks |
| [`src/codomyrmex/documentation/`](../../src/codomyrmex/documentation/README.md) | Distributable documentation package; its Docusaurus project and aggregated module copies (`src/codomyrmex/documentation/docs/modules/`) build the site published to GitHub Pages by [`.github/workflows/documentation.yml`](../../.github/workflows/documentation.yml). Do not edit aggregated copies as independent source |
| [`docs/verification/`](../verification/README.md) | Separate local dependency-ordering verification fixture for `src/codomyrmex/utils/graph.py` with a fictional publishing checklist and disposable pinned external `docxology/template` proof |
| `output/` and `site/` | Generated receipts, hydrated manuscript Markdown, variable snapshots/manifests, figures, rendered HTML/PDFs, and MkDocs builds; never edit as source |
| Git submodules | Upstream-owned worktrees with their own instructions and history |

Keep the reader site and external manuscript proofs strictly separate:

- **Native reader sites**: `docs/` is validated by `make docs-check` and built strictly by MkDocs (`site/`). The live GitHub Pages site is built from the package-local Docusaurus project under `src/codomyrmex/documentation/` and deployed solely by [`.github/workflows/documentation.yml`](../../.github/workflows/documentation.yml), which is the only workflow holding `pages: write`.
- **Codomyrmex technical report**: Raw sections under `docs/manuscript/` are Pandoc inputs excluded from direct MkDocs rendering. Hydration uses the pinned `docxology/template` revision declared in `docs/manuscript/config.yaml` when an adjacent clean checkout is available, or explicitly records the strict local fallback in standalone clones. The strict MkDocs hook validates `output/paper.html` and installs it at `site/manuscript/technical-report.html`.
- **Separate local graph verification proof**: [`docs/verification/README.md`](../verification/README.md) verifies only `src/codomyrmex/utils/graph.py` in an isolated worktree and renders its disposable proof through a separately pinned external `docxology/template` checkout. It is independent of both the native reader site and the Codomyrmex paper.

## Authoritative validation

Run the locked package target from the repository root:

```bash
make docs-check
```

It runs the locked documentation validators and strict MkDocs build, covering:

1. package documentation structure validation (`src/codomyrmex/documentation/documentation_website.py validate_docs`);
2. MCP tool specification validation: every tool an `MCP_TOOL_SPECIFICATION.md`
   documents must be defined by its module's code
   (`scripts/documentation/validate_mcp_tool_specs.py`);
3. API signature validation: call signatures shown in each module's
   `API_SPECIFICATION.md` (and its `docs/modules/` mirror) are compared with
   the real functions (`scripts/documentation/validate_api_signatures.py`);
4. scoped RASP README/AGENTS pair checking (`scripts/rasp_gap_report.py --check`);
5. package-wide README/AGENTS command, skill, and relative-link auditing
   (`scripts/documentation/audit_readme_agents.py --strict`);
6. comprehensive repository link validation (`scripts/documentation/validate_links_comprehensive.py`);
7. code-reference validation: every `import codomyrmex…` / `from codomyrmex…
   import …` in a fenced Python block is imported for real
   (`scripts/documentation/validate_code_references.py`);
8. content-quality, agent-structure, documentation quality gate, and triple-check validation;
9. a strict MkDocs build (`NO_MKDOCS_2_WARNING=1 uv run --locked --group docs mkdocs build --strict`).

The equivalent `just docs-check` recipe runs the repository validators and strict MkDocs build. Validation may write receipts beneath `output/` and the MkDocs build beneath `site/`; it does not rewrite editorial source files.

To install only the locked `docs` dependency group and run the strict MkDocs build directly (the same locked-group contract used by the non-publishing release workflow [`.github/workflows/docs-deploy.yml`](../../.github/workflows/docs-deploy.yml)):

```bash
uv sync --locked --no-dev --group docs
NO_MKDOCS_2_WARNING=1 uv run --locked --no-dev --group docs mkdocs build --strict
```

Local task shortcuts `make serve-docs`, `just docs-serve`, and `just docs-build` also invoke MkDocs through `uv run --locked --group docs` with `NO_MKDOCS_2_WARNING=1`. In CI, [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) runs `make docs-check` (`uv sync --locked --group docs --all-extras --dev`), [`.github/workflows/docs-deploy.yml`](../../.github/workflows/docs-deploy.yml) runs the non-publishing tag/manual strict MkDocs check with pinned `uv` (`0.13.5`) and `uv sync --locked --no-dev --group docs` (`contents: read` only), and [`.github/workflows/documentation.yml`](../../.github/workflows/documentation.yml) is the sole workflow that builds and publishes the Docusaurus site to GitHub Pages.

### GitHub Pages regression checks

The [Pages workflow](../../.github/workflows/documentation.yml) runs on matching
PRs and pushes to `main`, including changes to the build configuration,
`pyproject.toml`, `uv.lock`, `.gitmodules` and module `SECURITY.md` files.
Only a successful push pipeline on `main` can deploy. Manual checks do not publish.

The rendered site must pass **both** comparisons:

1. The exact protected source (the PR base, the commit before a main push, or
   `main` for a manual run) is built on a clean runner without candidate code,
   dependency caches or artifacts. The runner reads the Node major and the
   aggregation, install, render and validation commands from **that checkout's**
   workflow. The comparison uses its verified build ZIP.
2. The nearest successful Pages publication on that source's first-parent
   history is authenticated separately. Its deployment, job, run, archive and
   digest must match. Changes since publication do not turn the historical
   archive into a build of the protected source.

The checker and publication selector come from the protected commit. New or
increased broken links or a removed reviewed page against **either** reference
fail the gate. Existing debt is reported separately. Missing evidence, an
unverifiable publication or a digest mismatch blocks the comparison; the job
does not try an older publication. Inspect `link-check-report` for the two
audit JSON files, summaries and `link-baseline-provenance.json`. If selection
itself fails, inspect the authentication step before rerunning. Candidate
health alone is diagnostic and cannot satisfy either comparison.

The link checker requests only `deployments: read` and `actions: read` to
verify deployment and workflow provenance. Only the isolated publication step
receives the token for these requests; it is removed from the environment
before Git runs and is not passed to candidate code. Metadata requests are
limited to this repository's provenance endpoints and never follow redirects.
The archive download separately validates its storage redirect and does not
forward the token. These read permissions cannot publish to Pages.

The `pull_request` workflow definition itself is reviewable PR content.
Review changes to the orchestration before merging: checkout isolation does
not enforce a server-side required workflow. When changing a build step's
name, environment or execution model, keep the protected recipe reader
compatible with both revisions before landing the new recipe.

The protected checker's legacy JSON key `published_baseline_source` names the
comparison source. In `link-audit-protected.json` this is the **isolated build**,
not a publication. Only `publication` in the provenance file is a deployment.

Run the local ZIP and Git history cases without a deployment:
`uv run --locked --group docs python -m pytest tests/unit/documentation/test_mounted_baselines.py`.

Run the manuscript integrity check separately when manuscript inputs or
publication artifacts change:

```bash
make manuscript-check
```

After rendering a release candidate, require the stronger source-current and
PDF/UA-2 gate as well:

```bash
make manuscript-pdf-check
```

This strict target requires the rendered HTML, tagged content/distribution PDFs,
qpdf/pdfinfo/veraPDF receipts, current source/configuration hashes, and a
source-current release bundle. It is intentionally separate from the lighter
input/provenance check because generated publication artifacts are not checked
into the source tree.

## README and AGENTS contracts

The RASP pair check governs live directories under `src/codomyrmex/`, `docs/`,
`projects/`, `scripts/`, `config/`, and `.github/`. The broader auditor adds the
repository root and documented test directories, while respecting the same
submodule, vendor, cache, and generated-tree exclusions.

```bash
# Read-only presence check; nonzero when a governed directory has a gap
uv run --locked python scripts/rasp_gap_report.py --repo-root . --check

# Generate the durable gap report intentionally
uv run --locked python scripts/rasp_gap_report.py --repo-root .

# Validate pairs, headings, local links, documented Python paths, and skills
uv run --locked python scripts/documentation/audit_readme_agents.py \
  --repo-root . --strict
```

The last command writes portable JSON and Markdown receipts to
`output/readme_agents_audit.{json,md}`. Legacy version labels, generic leaf
copy, and duplicated generated punctuation are inventoried separately from
blocking integrity errors. A generic phrase can be unhelpful without being
factually wrong; review those files in bounded hand-pass batches.

README and AGENTS files have distinct roles:

- `README.md` explains what a directory contains, who uses it, and how to run
  or navigate it.
- `AGENTS.md` defines scope, ownership, constraints, validation, and safe
  mutation boundaries for automated contributors.
- `SPEC.md` records normative behavior where that directory owns a functional
  contract.

Do not duplicate long inventories in both README and AGENTS. Prefer links to an
authoritative specification or generated inventory.

## Hand-pass freeze and generation safety

A repository-wide README/AGENTS hand pass is active. Do not run broad bootstrap,
enrichment, placeholder-repair, or missing-file generators in apply mode while
the tree is frozen.

Protection markers must appear near the beginning of a reviewed file:

```html
<!-- readme: curated -->
<!-- agents: curated -->
```

Preview module mirror changes one module at a time:

```bash
uv run --locked python scripts/documentation/enrich_module_docs.py \
  --repo-root . --dry-run --module <module>
```

Applying is deliberately explicit:

```bash
uv run --locked python scripts/documentation/enrich_module_docs.py \
  --repo-root . --apply --module <module>
```

Existing unmarked files are preserved unless the matching
`--force-readmes`, `--force-agents`, or `--force-specs` flag is supplied.
Curated README/AGENTS files remain protected under force. Review the dry-run
diff and current Git status before applying.

The broad bootstrap also supports `--dry-run`, but its output is discovery
evidence during the freeze:

```bash
uv run --locked python \
  -m codomyrmex.documentation.scripts.bootstrap_agents_readmes \
  --repo-root . --dry-run
```

The placeholder checker is likewise fail-closed:

```bash
uv run --locked python \
  -m codomyrmex.documentation.scripts.placeholder_check \
  --repo-root . --dry-run
```

Use `--apply` only after the freeze is lifted and the complete proposed path
set has been reviewed. It skips configured submodules by default.

Use `--repo-root . --dry-run` with the package scripts
`fix_markdown_newlines.py`, `fix_placeholders.py` and `fix_script_specs.py`.
Only [recognized placeholder blocks and exact stubs](../../src/codomyrmex/documentation/scripts/SPEC.md#scoped-markdown-repairs)
qualify for specification replacement. A normal heading alone is preserved.
The same preview flags work with `scripts/maintenance/enrich_boilerplate_docs.py`,
which defaults to the checkout containing the script and scans only
`src/codomyrmex` and `projects`. The comprehensive link gate also covers test
specifications and the packaged module mirror. Check mirror drift without
rewriting files using the following command.

```bash
uv run --locked python scripts/documentation/fix_docusaurus_module_links.py --repo-root . --check
```

## JSON module summaries

Run `uv run --locked python scripts/documentation/doc_generator.py scripts/doc_inventory.py --format json`
to inspect module metadata on stdout. For file output, select a dedicated
directory with `--output`. Review the relative paths before using `--overwrite`
to refresh matching generated documents. The [script guide](../../scripts/documentation/README.md#json-module-summaries)
describes collisions, link restrictions and per-file publication.

## Counts and evidence

Volatile counts must come from shared producers:

```bash
uv run --locked --all-groups --all-extras python scripts/doc_inventory.py
uv run --locked --all-groups --all-extras python scripts/doc_inventory.py --manifest --pytest
uv run --locked python scripts/src_structure_audit.py --json
```

Record current definitions and dated snapshots in
[`docs/reference/inventory.md`](../reference/inventory.md). Entry points such as
[`docs/README.md`](../README.md) and [`docs/index.md`](../index.md) should link
to that inventory rather than duplicating volatile counts or making unbounded
production-grade claims, while historical release notes keep their original
point-in-time figures. Do not copy old MCP tool, test, workflow, module,
bibliography, or figure totals into unrelated glossaries and citation files.

For technical-report claims, distinguish:

- formal properties established by code structure or proof;
- deterministic fixtures and contract tests;
- observed empirical measurements;
- hypotheses and roadmap work;
- external or best-effort validation boundaries.

Local ledger integrity is not evidence that an external action occurred or was
safe. Publication, DOI assignment, deployment, and independent accessibility
conformance remain separate status layers.

## Links and commands

- Use relative Markdown links for repository files.
- Link to the actual source file when a local mirror does not contain the
  target.
- Link directories to a real `README.md` or index surface when the destination
  is ambiguous.
- Write repository-root commands unless a different working directory is
  stated immediately before the command.
- Use `uv run --locked` and the appropriate dependency group for reproducible
  contributor commands.
- Never document a Python file, shell script, skill, or console command without
  confirming that it exists in the current checkout.
- Do not put absolute home paths, tokens, or credentials in examples or
  generated receipts.

The MkDocs hook in `scripts/documentation/mkdocs_hooks.py` rewrites valid
repository-file links outside `docs/`, canonicalizes supported directory links,
and resolves README/index collisions. Missing targets remain unresolved so
strict mode fails.

## Examples

Examples should use public, explicit imports and real signatures:

```python
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)
logger.info("documentation example")
```

Avoid wildcard imports, invented result shapes, placeholder secrets, and APIs
that exist only in prose. Test executable examples when practical; otherwise
label them as illustrative and keep them outside copy-paste command blocks.

`make docs-check` imports every `codomyrmex` name shown in a Python block, so a
moved or renamed API fails the gate instead of silently rotting in a README.
Check a single file while editing:

```bash
uv run --locked --group docs --all-extras python scripts/documentation/validate_code_references.py --repo-root . docs/path/to/page.md
```

A block that deliberately shows code which does not exist yet — for example a
tutorial step that creates a new module — is skipped when the line directly
above its opening fence is `<!-- docs-check: skip-imports -->`. Use the marker
only for that; documentation of shipped APIs must import cleanly.

### MCP tool specifications

`make docs-check` also compares every `MCP_TOOL_SPECIFICATION.md` (in
`src/codomyrmex/` and the `docs/modules/` mirrors) with the tools the code
defines. Tools are found statically, without importing modules: functions
decorated with `@mcp_tool` (using its `name=` argument when given), FastMCP
`@<server>.tool()` registrations, `get_tool_definitions()` adapters, and the
PAI bridge's static `TOOL_DEFINITIONS`. The `codomyrmex.` prefix the bridge
adds is ignored when comparing names.

A tool counts as documented when it appears in a heading
(`` ## Tool: `name` ``, `` ### `name` ``, `## name`), on the line after a
`### 2. Invocation Name` heading, or in the first column of a table headed
`Tool`, `Tool Name`, `Invocation`, `Exposed name` or `Implemented Tool Function`.
Each documented name must be defined in the specification's own package (or be
a static bridge tool); otherwise the gate fails. Real tools that a package's
specification does not mention are listed as informational only. Check a single
specification while editing:

```bash
uv run --locked --group docs python scripts/documentation/validate_mcp_tool_specs.py --repo-root . src/codomyrmex/cache/MCP_TOOL_SPECIFICATION.md
```

Describe Python helpers that are not MCP tools in prose or in a table headed
`Function`, not as tool headings. A specification that intentionally documents
planned tools is skipped when it contains `<!-- docs-check: skip-mcp-tools -->`.

### API specification signatures

`make docs-check` also checks the signatures in every `API_SPECIFICATION.md`
under `src/codomyrmex/` and `docs/modules/`. A signature is a heading code span
such as ``### Function: `run_pipeline(pipeline_name: str, config_path: str | None = None) -> Pipeline` ``,
a declaration-style `def name(...): ...` (or a bodiless `def` line) in a Python
block, or a block that only lists `Name(param: type, ...)` signatures. Each is
resolved inside the specification's own package (`codomyrmex.<module>`); a
bare method name under a heading that names a class (``### Class: `Pipeline` ``,
`### Pipeline`) or a submodule is resolved on that class or module. Parameter
names, not annotations or defaults, are compared with `inspect.signature`, and
two kinds of drift fail the gate:

- a documented parameter the callable does not accept (unless it takes
  `**kwargs`), including a documented `*args`/`**kwargs` it does not have;
- a required parameter of the callable that the documentation leaves out.

Anything the checker cannot parse or resolve with confidence is skipped and
listed under `unresolved` in `output/documentation/api_signatures.json`:
`name()` used as a plain reference, a name defined in several submodules, a
method of a class that does not exist, example `def`s with a real body, and
modules whose optional dependency is not installed. Check one file while
editing:

```bash
uv run --locked --group docs --all-extras python scripts/documentation/validate_api_signatures.py --repo-root . src/codomyrmex/<module>/API_SPECIFICATION.md
```

Put `<!-- docs-check: skip-signatures -->` on the line directly above a heading
(which also skips everything nested under it) or a fence to exclude a planned
or intentionally abbreviated signature. Fix shipped APIs instead of skipping
them, and update the `docs/modules/<module>/` mirror together with the
`src/` copy.

## Markdown style

`.markdownlint.yaml` holds the Markdown rules used by the pre-commit
`markdownlint` hook (which lints the Markdown files a change touches) and by
editors. It enables every default rule except line length (MD013), inline HTML
(MD033), a leading H1 (MD041) and bare URLs (MD034, because `<url>` autolinks
break the Docusaurus MDX build), and sets two project conventions:

- nested lists are indented by four spaces (MD007), which Python-Markdown and
  therefore MkDocs require for nesting;
- repeated headings are allowed when they have different parents (MD024
  `siblings_only`), so every class can have its own `Methods` section.

`.markdownlintignore` excludes third-party checkouts and documents that must
stay byte-for-byte identical to upstream (for example `FPF-Spec.md`, which
`codomyrmex.fpf` parses). Fix what you touch with:

```bash
npx markdownlint-cli --config .markdownlint.yaml --fix path/to/file.md
```

In tables, escape a literal pipe inside a code span as `\|` (for example
`` `str \| None` ``); otherwise it starts a new cell.

## Mermaid diagrams

Use fenced `mermaid` blocks with theme-neutral syntax:

- avoid hard-coded `style`, `classDef`, and theme colors;
- use `subgraph graph_id [Human-readable label]`;
- quote labels containing punctuation;
- avoid reserved identifiers such as `end` and `graph`;
- connect edges to real nodes, not renderer-dependent subgraph identifiers.

Repository maintenance helpers:

```bash
uv run --locked python scripts/strip_mermaid_style_lines.py
uv run --locked python scripts/normalize_mermaid_subgraphs.py
```

Review their diffs before retaining changes.

## Review checklist

- The reader-facing purpose and working directory are clear.
- Commands and code examples execute against current source.
- README, AGENTS, SPEC, API, MCP, PAI, security, tests, and changelog surfaces
  agree where the change affects them.
- Counts are generated and dated, not independently hard-coded.
- Internal links, headings, anchors, and directory destinations resolve.
- Figures have captions, concise alternatives, long descriptions when needed,
  evidence classes, and redundant encodings.
- Claims preserve negative results, limitations, and external validation
  boundaries.
- Generated output was refreshed in producer order and is not being mistaken
  for editable source.
- `make docs-check` and relevant manuscript/package tests pass.

## Navigation

- [Developer documentation index](README.md)
- [Testing strategy](testing-strategy.md)
- [Inventory](../reference/inventory.md)
- [README/AGENTS hand-pass tracker](../plans/readme_agents_hand_pass.md)
- [Repository agent contract](../../AGENTS.md)
- [Environment setup](environment-setup.md)
- [Authored manuscript guide](../manuscript/README.md)
- [Manuscript producer module guide](../modules/manuscript/README.md)
- [Local graph verification](../verification/README.md)
