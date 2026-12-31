<!-- readme: curated -->

# Package-native documentation scripts

This package contains reusable scanners, validators, and historical repair
utilities. Repository-level entry points and the canonical MkDocs composition
live in [`scripts/documentation/`](../../../../scripts/documentation/).

## Supported validation

```bash
uv run --locked python \
  src/codomyrmex/documentation/scripts/triple_check.py \
  --repo-root . --fail-on-issues
```

The triple-check produces `output/triple_check_report.md`. It analyzes
documentation completeness and consistency without rewriting source.

The checkout-local checks resolve the repository root from their script paths.
`check_doc_links.py` exits 1 on broken links or an unavailable `docs/` tree.
`validate_code_examples.py` parses Python blocks in that tree without executing
them and writes `@output/code_examples_validation_report.json`. It exits 1 for
invalid syntax, processing failures or a missing documentation directory.
`validate_links.py` inspects README and AGENTS files throughout the checkout
and exits 1 for broken file links. It skips same-page fragments.
`audit_agents_filepaths.py` saves `output/agents_filepath_audit.json`.
All four checks exit 1 on incomplete traversal or unreadable inputs. The two
JSON reports mark incomplete scans with `complete: false` and list the affected
checkout-relative paths under `processing_errors`.

## Mutation classes

| Class | Examples | Rule |
| :--- | :--- | :--- |
| Read-only analysis | `triple_check.py`, `audit_structure.py`, `validate_links.py` | Safe only within documented scope; receipts may be written |
| Previewable repair | `placeholder_check.py`, `repair_triple_check_completeness.py` | Use explicit `--dry-run` first |
| Broad generation | `bootstrap_agents_readmes.py`, `generate_missing_readmes.py` | Do not run during the hand-pass freeze |
| Marker management | `apply_curated_markers.py` | Preview the complete path set; never use as a substitute for review |
| Legacy maintenance | `fix*.py`, `clean*.py`, `remove_placeholders.py` | Inspect source and current tests before use; CLI behavior varies |

`placeholder_check.py` requires `--dry-run` or `--apply` and skips configured
submodules unless explicitly told otherwise. Its replacement logic guarantees
a single terminal period for the generic source-system placeholder.

The three repairs `fix_markdown_newlines.py`, `fix_placeholders.py` and
`fix_script_specs.py` also require an explicit mode. Preview them with
`--repo-root . --dry-run`. They report relative paths and skip curated files,
symlinks, nested repositories, configured submodules and generated mirrors.
A heading such as `## Core Concept` is insufficient to trigger repair.
See the [recognized placeholders](SPEC.md#scoped-markdown-repairs).

## Safe placeholder preview

```bash
uv run --locked python \
  -m codomyrmex.documentation.scripts.placeholder_check \
  --repo-root . --dry-run
```

Do not switch this command to `--apply` while the README/AGENTS hand-pass
freeze is active.

## Navigation

- [Agent instructions](AGENTS.md)
- [Documentation package](../README.md)
- [Repository tooling](../../../../scripts/documentation/README.md)
- [Maintenance guide](../../../../docs/development/documentation.md)
- [Repository root](../../../../README.md)
