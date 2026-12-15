# Version Migration Guide

## Upgrade from 1.3.1 to 2026.12.0

The package keeps its name, Python imports and console command. This version
change does not require rewriting imports, data or configuration. The minimum
Python version is 3.11.5. The [changelog](../../CHANGELOG.md) describes behavior
changes separately from the numbering scheme.

### Interpret calendar versions

`YYYY.M.N` is a PEP 440 release with the UTC year, unpadded month (1–12)
and a nonnegative serial. The first release of each month starts at zero:
`2026.12.0`, `2026.12.1`, then `2027.1.0` for the first January release.
The date is chosen when preparing the release. Installation, import and
rebuilding a checkout never advance its version.

Compare versions numerically with a PEP 440 resolver, not strings:
`2026.9.10` follows `2026.9.9` and precedes `2026.10.0`. A change of year
does not imply a breaking change, and a same-month update does not promise
compatibility. API, MCP protocol, individual skill and report versions remain
independent.

### Review constraints before upgrading

- `==1.3.1`, `~=1.3.1`, `1.*` and `<2` exclude calendar releases.
  An open `>=1.3.1` can admit them without further action.
- For a tested artifact, pin `codomyrmex==2026.12.0` once available.
  `>=2026.12.0,<2027.1.0` allows December updates, not a compatibility
  guarantee. Review release notes and refresh the consumer lock explicitly.
- Keep the previous lock and environment until downstream tests pass. Roll
  back by restoring the previous dependency selection and its matching lock.

### Verify a checkout without relying on a package index release

In a fresh checkout of the desired revision:

```bash
uv sync --locked --no-default-groups
uv run --no-sync codomyrmex --version
uv run --no-sync python -c "import codomyrmex; print(codomyrmex.get_version())"
```

Both commands print the same number without a `v` prefix. Only Git release
tags use `vYYYY.M.N`. See [maintainer checks](../../scripts/release/README.md)
for version selection, distribution verification and release boundaries.

## 🔗 Related Documentation

- **[Installation Guide](../getting-started/installation.md)**: Fresh installation procedures
- **[Troubleshooting](../reference/troubleshooting.md)**: Migration troubleshooting
- **[API Reference](../reference/api.md)**: API compatibility information
- **[Setup Guide](../getting-started/setup.md)**: Configuration and setup options

---

## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../docs/README.md)
- **Home**: [Repository Root](../../README.md)
