# Documentation MCP tool specification

The documentation module exposes three `@mcp_tool`-decorated tools: two in
`mcp_tools.py` (`@mcp_tool(category="documentation")`) and one script entry
point in `scripts/auto_generate_docs.py` (`@mcp_tool()`). Their registered
names are namespaced with `codomyrmex.`.

## `codomyrmex.generate_module_docs`

Plans or generates one top-level module's source-derived `PAI.md`. Despite the
legacy function name, it does not generate README, AGENTS, or SPEC files.

### Input

| Field | Type | Required | Default | Contract |
| :--- | :--- | :---: | :---: | :--- |
| `module_name` | string | yes | — | Lowercase Python package name under `src/codomyrmex`; separators and traversal are rejected |
| `dry_run` | boolean | no | `true` | When true, generate and hash proposed content without writing |

### Success

```json
{
  "status": "success",
  "message": "PAI documentation planned for documentation",
  "operation": "generate_pai_md",
  "paths": ["src/codomyrmex/documentation/PAI.md"],
  "content_sha256": "<64 lowercase hexadecimal characters>",
  "executed": false,
  "dry_run": true
}
```

With `dry_run=false`, `executed` is true only after `PAI.md` is written.

### Error

```json
{
  "status": "error",
  "message": "<bounded error description>",
  "executed": false,
  "dry_run": true
}
```

### Trust and idempotency

- Default dry-run calls are read-only.
- `dry_run=false` replaces the target module's `PAI.md` and therefore requires
  explicit write authority.
- A repeated dry run is deterministic for unchanged source inputs.
- A repeated apply is content-idempotent for unchanged inputs, but still
  performs a filesystem write.
- The tool must not be invoked in apply mode during the active broad
  README/AGENTS hand-pass without a reviewed module-specific reason.

## `codomyrmex.audit_rasp_compliance`

Checks Python packages for the package-native RASP quartet: README, AGENTS,
SPEC, and PAI.

### Input

| Field | Type | Required | Contract |
| :--- | :--- | :---: | :--- |
| `module_name` | string or null | no | Omit for `src/codomyrmex`; otherwise use one validated top-level package name |

### Success

```json
{
  "status": "success",
  "compliant": false,
  "missing_count": 3,
  "modules_with_gaps": 1
}
```

`missing_count` is the number of individual missing RASP files, not the
underlying `audit_rasp()` exit code. `modules_with_gaps` counts affected
packages.

### Error

```json
{
  "status": "error",
  "message": "<bounded error description>"
}
```

The audit is read-only. It does not use the broader repository RASP exclusions
or replace the strict README/AGENTS and MkDocs gate.

## `codomyrmex.generate_documentation`

Defined in `scripts/auto_generate_docs.py` (both as a module-level function and
as `AutoDocumentationGenerator.generate_documentation`). Regenerates `README.md`
and `AGENTS.md` files for one or all modules under `<repo_root>/src/codomyrmex`
using `SmartTemplateEngine`.

### Input

| Field | Type | Required | Default | Contract |
| :--- | :--- | :---: | :---: | :--- |
| `repo_root` | string or null | no | `null` | Repository root path; defaults to `Path.cwd()` when omitted |
| `module_name` | string or null | no | `null` | Optional module name under `src/codomyrmex`; when omitted, processes all discovered modules |

### Output

Returns an `integer` exit code: `0` when at least one module was generated, or
`1` when no matching modules were found or none succeeded.

### Trust and idempotency

- The module-level `generate_documentation` wrapper instantiates
  `AutoDocumentationGenerator(repo_path)` with `dry_run=False`, so it writes
  `README.md` and `AGENTS.md` directly on disk.
- Invoking the method form `AutoDocumentationGenerator.generate_documentation(module_name=None)`
  honors the instance's `dry_run` flag.

## Compatibility change

The generation tool now defaults to `dry_run=true`, reports execution state and
a content hash, validates package names, and accurately describes its PAI-only
scope. The audit tool now returns a real missing-file count plus the number of
packages with gaps.

## Navigation

- [Package overview](README.md)
- [API specification](API_SPECIFICATION.md)
- [Functional specification](SPEC.md)
- [Security](SECURITY.md)
