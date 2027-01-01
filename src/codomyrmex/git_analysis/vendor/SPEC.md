# git_analysis/vendor — Behavioral Specification


**Version**: v1.3.0 | **Status**: Active | **Last Updated**: December 2026

## Purpose

Holds reference documentation for optional third-party tools consumed by
`git_analysis`. The GitNexus source tree is not committed or registered as a
submodule here; it is cloned separately when vendor-mode fallback is needed.

## Vendor Policy

### What Gets Vendored

A dependency is vendored here if:
1. It is a standalone tool (not a Python package) consumed via subprocess
2. Vendoring provides offline availability or version pinning benefits
3. The tool has a stable API that does not require frequent updates

Python packages (including Node.js packages installed via npm) are NOT vendored —
they are declared as dependencies in `pyproject.toml` or `package.json`.

### Optional GitNexus Checkout

`src/codomyrmex/git_analysis/vendor/gitnexus` is not declared in `.gitmodules`
and is not present in a fresh clone. To use the vendor fallback:

```bash
git clone https://github.com/abhigyanpatwari/GitNexus src/codomyrmex/git_analysis/vendor/gitnexus
cd src/codomyrmex/git_analysis/vendor/gitnexus
git checkout <sha>   # pin to a specific commit
npm install && npm run build
```

### Pinning Policy

1. **Always pin to a specific commit** — never track `HEAD` of an external branch.
2. **Document the pin** in the commit message when updating a local checkout.
3. **Test before updating** — run the affected MCP tools after updating.
4. **Review changelogs** — check the upstream changelog for breaking API changes.

## GitNexus Integration Specification

| Property | Value |
|----------|-------|
| Source | `https://github.com/abhigyanpatwari/GitNexus` |
| Type | optional local checkout (not a git submodule) |
| Usage | Invoked via `npx gitnexus` or `node vendor/gitnexus/dist/index.js` |
| Build required? | Only for vendor fallback (`npm install && npm run build`) |

## Behavioral Constraints

1. **No RASP docs inside `gitnexus/`**: A local checkout is external code. We do not
   add or modify files inside `gitnexus/` — any missing RASP docs there are intentional.

2. **Graceful degradation**: The `git_analysis` module MUST handle `gitnexus/` being
   absent without crashing. All GitNexus tools return error dicts.

3. **No auto-build in CI**: CI does not populate or build `vendor/gitnexus/dist/`. It uses
   `npx` which downloads on first run, or skips if Node.js is unavailable.

4. **Not initialized on clone**: `.gitmodules` does not register this path. Contributors
   clone and build it explicitly only if they want vendor-mode operation.

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../../../README.md)
