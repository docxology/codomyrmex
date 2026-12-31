# Package-native documentation scripts specification

## Purpose

This directory contains reusable documentation scanners and historical
generators. It is not a uniform CLI framework: each maintained mutator must
declare and test its own safety contract.

## Maintained contracts

### Checkout validation

The navigation checks include root-level README and AGENTS files.
`check_doc_links.py` and `validate_code_examples.py` read the checkout's
`docs/` directory and return 1 if it is missing, a file cannot be processed,
or the corresponding validation fails. All four checks report inaccessible
subtrees, continue with readable siblings and exit 1 on incomplete scans.
JSON reports distinguish scan completeness from validation results with
`complete` and a sorted `processing_errors` list of checkout-relative paths.
Template API extraction lists public synchronous and asynchronous functions
defined at module scope.

### `triple_check.py`

- analyzes the selected repository without rewriting editorial source;
- writes the documented report path;
- returns nonzero with `--fail-on-issues` when blocking findings remain.

### `placeholder_check.py`

- requires exactly one of `--dry-run` or `--apply`;
- excludes configured Git submodules by default;
- preserves bytes in dry-run;
- consumes optional terminal punctuation before inserting a single-period
  replacement;
- returns nonzero when a file cannot be processed.

### `bootstrap_agents_readmes.py`

- supports preview mode and curated markers;
- owns only configured first-party surfaces;
- excludes vendor, generated, submodule, and protected module-mirror paths;
- must not run in apply mode during the hand-pass freeze.

### Scoped Markdown repairs

`fix_markdown_newlines.py` decodes escaped newlines in single-line Markdown.
`fix_placeholders.py` replaces a complete generated block of bracketed
prompts in test and documentation specifications. It preserves the
surrounding text, including existing navigation. The legacy stubs `Core Concept`
and `Requirement 1` qualify only when one is the entire file. Headings and
references in populated specifications are preserved.
`fix_script_specs.py` fills missing or empty specs immediately under `scripts/`
and recognizes a single bracketed functional-requirements prompt naming the
directory. Short hand-written specifications remain intact.

All three require exactly one of `--dry-run` and `--apply`. The default root
is the current directory. Reports use paths relative to `--repo-root`. File
read and write failures cause a nonzero exit. Only first-party files outside
generated trees, curated files, symlinks and nested repositories are eligible.

## Legacy commands

Other fix, clean, enhancement, marker, and missing-file scripts retain
historical behavior. They are not safe merely because they live in this
package. Before use, inspect source, CLI defaults, exclusions, symlink behavior,
and tests. Add fail-closed modes before promoting a legacy mutator into an
authoritative workflow.

## Reports

Durable receipts must use deterministic ordering and repository-relative paths
and must not contain credentials or absolute home paths.

## Testing

Use real temporary files and subprocesses. Verify help/no-mode/dry-run are
read-only, apply scope is bounded, failures are nonzero, and submodule and
curated boundaries are preserved.

## Navigation

- [README](README.md)
- [Agent guidance](AGENTS.md)
- [Parent package](../SPEC.md)
- [Repository tooling specification](../../../../scripts/documentation/SPEC.md)
