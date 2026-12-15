# Release Module — MCP Tool Specification

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: July 2026

## Overview

Three MCP tools expose strict release validation and real local builds. No MCP
tool publishes remotely or prepares a technical-report bundle.
All three tools default to the running package version, not a protocol
version. Explicit versions are still accepted. Skips never count as executed tests.

## `release_validate`

Accepts optional evidence fields for tests, coverage, typing, security,
documentation, and artifact verification. These scalar fields are diagnostic
only at the MCP trust boundary; they are never release attestation. The tool
therefore reports `status: "blocked"` and `certified: false` until a separate
source-bound release workflow has produced and verified the required receipts.
Omitted required categories also remain missing and block certification under
the default strict policy.

Important response fields are `certified`, `pass_rate`, `blockers`, and the
per-check `category`, `status`, and `value`.

## `release_build`

Parameters:

- `name`
- `version`
- `python_requires`
- `source_dir`
- `output_dir`

Runs a real isolated `uv build`. Each returned artifact includes `filename`,
`path`, `format`, `media_type`, `size_bytes`, complete `sha256`, and complete
`sha512`. `success` is false when the command, count, embedded package metadata,
or archive-member safety inspection is invalid. Unsafe absolute, traversing,
SCM, cache, and private-environment paths are never copied from the isolated
stage; neither are files embedding the active source or user-home path.

## `release_certification_report`

Accepts the same diagnostic categories as `release_validate` and returns the
fail-closed result as Markdown. Missing categories and the absence of verified
source-bound receipts remain visible as blockers; caller-entered metrics cannot
certify a release.

## Publication Interface Boundary

Use the direct API or CLI for publication bundles:

```bash
python -m codomyrmex.release publication prepare
python -m codomyrmex.release publication verify BUNDLE
python -m codomyrmex.release publication plan BUNDLE --target github
```

Remote publication execution is intentionally unavailable.
