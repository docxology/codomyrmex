<!-- readme: curated -->

# Repository documentation tooling

This directory contains the repository-level audits, MkDocs integration, and
reviewed maintenance commands used by `make docs-check`. It is separate from
the distributable `codomyrmex.documentation` package.

## Authoritative validation

From the repository root:

```bash
make docs-check
```

For focused diagnosis:

```bash
uv run --locked --group docs python scripts/rasp_gap_report.py \
  --repo-root . --check
uv run --locked --group docs python scripts/documentation/audit_readme_agents.py \
  --repo-root . --strict
uv run --locked --group docs python scripts/documentation/validate_links_comprehensive.py \
  --repo-root . --format both --fail-on-broken
uv run --locked --group docs python scripts/documentation/validate_agents_structure.py \
  --repo-root . --format both --fail-on-invalid
```

The README/AGENTS auditor writes
`output/readme_agents_audit.{json,md}`. Other validators document their receipt
paths in `--help` and command output. The aggregate quality gate consumes the
JSON receipts produced by the preceding validators, so the canonical
composition emits both human-readable Markdown and machine-readable JSON.

## Tool groups

| Tool | Role | Mutation boundary |
| :--- | :--- | :--- |
| `audit_readme_agents.py` | Pair, heading, command, skill, and local-link integrity | Reports only |
| `validate_links_comprehensive.py` | Repository Markdown links | Reports only |
| `validate_mcp_tool_specs.py` | Documented MCP tool names against static registrations | Reports only; missing documentation is informational |
| `validate_api_signatures.py` | Documented callable parameter names against runtime signatures | Reports only; unresolved signatures are explicit findings |
| `analyze_content_quality.py` | Content-quality metrics | Reports only |
| `validate_agents_structure.py` | AGENTS structure and required sections | Reports only |
| `enforce_quality_gate.py` | Aggregated documentation policy | Reports only |
| `mkdocs_hooks.py` | Repository-file and directory-link rewriting for MkDocs | Build-time transformation |
| `enrich_module_docs.py` | Source-derived `docs/modules/<name>/` mirrors | Explicit `--apply`; curated files protected |
| `bootstrap_agents_readmes.py` | Wrapper for broad leaf-doc bootstrap | Preview first; frozen during hand pass |
| `fix_docusaurus_module_links.py` | Legacy Docusaurus mirror link repair | Use `--check` for a read-only drift report |
| `doc_generator.py` | Python module summaries | JSON goes to stdout unless `--output` selects a directory |

Other scripts in this directory are maintenance utilities, not implied release
gates. Inspect their `--help`, source, Git impact, and proposed path set before
running them.

The specification validators fail with `--fail-on-broken` when a documented
tool is absent or a resolved signature has unsupported or missing required
parameters. The API checker imports documented packages, requiring their
optional dependencies where applicable. Unresolved signatures and undocumented
tools remain visible in JSON receipts; a passing check does not establish
complete API documentation, runtime tool availability, or scientific validity.

## JSON module summaries

Preview a module on stdout or write one JSON file per module in a dedicated
directory. A directory input preserves its relative package paths, so
`first/config.py` and `second/config.py` produce separate documents.

```bash
uv run --locked python scripts/documentation/doc_generator.py scripts/doc_inventory.py --format json
uv run --locked python scripts/documentation/doc_generator.py scripts/documentation --format json --output output/modules
```

Existing files block the write. To refresh documents after reviewing the
selected tree, repeat the second command with `--overwrite`. This applies to
all matching module documents in that invocation. Other content, input
aliases, linked parents and linked files are refused. Use an unlinked path
without `..` on a filesystem that supports hard links. Each document is
published separately, so a later write failure can leave earlier documents
complete. See the [output contract](SPEC.md#json-module-summaries).

## Safe module-doc workflow

The module enricher is fail-closed:

```bash
# Preview one module
uv run --locked python scripts/documentation/enrich_module_docs.py \
  --repo-root . --dry-run --module <module>

# Apply reviewed changes to one module
uv run --locked python scripts/documentation/enrich_module_docs.py \
  --repo-root . --apply --module <module>
```

Existing unmarked files require an explicit per-file-type force flag.
`<!-- readme: curated -->` and `<!-- agents: curated -->` files are never
overwritten by the enricher.

## Hand-pass freeze

The package-wide README/AGENTS hand pass is active. Do not run broad bootstrap,
enrichment, or repair commands in apply mode. Use read-only audit output for
discovery and make bounded, reviewed edits. See the
[hand-pass tracker](../../docs/plans/readme_agents_hand_pass.md).

## Placeholder repair

The package-native placeholder checker also requires an explicit mode:

```bash
uv run --locked python \
  -m codomyrmex.documentation.scripts.placeholder_check \
  --repo-root . --dry-run
```

`--apply` is intentionally omitted here while the freeze is active. The
producer now consumes optional terminal punctuation so a future approved repair
does not generate doubled periods.

The [package script guide](../../src/codomyrmex/documentation/scripts/README.md)
describes the preview modes for newline and specification repairs. Preview
boilerplate enrichment with `uv run --locked python scripts/maintenance/enrich_boilerplate_docs.py --repo-root . --dry-run`.
Keep these commands in preview mode during the hand-pass freeze.

## Navigation

- [Agent instructions](AGENTS.md)
- [Documentation maintenance guide](../../docs/development/documentation.md)
- [Parent scripts](../README.md)
- [Repository root](../../README.md)
