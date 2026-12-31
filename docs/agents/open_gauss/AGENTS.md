<!-- agents: curated -->

# Agent guidance for OpenGauss documentation

## Purpose

This directory documents Codomyrmex's integration boundary with the OpenGauss
project. The human-facing overview is [README.md](README.md).

## Development Guidelines

- Treat OpenGauss as a separate project. It is not registered as a submodule
  in this revision, and the historical `github.com/docxology/OpenGauss`
  repository is not available as a verifiable upstream link.
- Do not reintroduce the removed wrapper or fixed test-count claims.
- Keep Codomyrmex documentation focused on initialization, ownership, and
  navigation. Detailed OpenGauss behavior belongs in its upstream docs.
- Do not run broad documentation generators over this curated directory.
- Preserve credentials: examples may name environment variables but must never
  contain tokens or user-specific paths.

## Key Files

- [README.md](README.md) — integration and installation boundary
- Upstream OpenGauss README — upstream operational authority (consult current
  upstream documentation; the historical docxology fork link is unavailable)
- [`.gitmodules`](../../../.gitmodules) — repository ownership declaration

## Validation

Check relative links and verify the recorded submodule inventory:

```bash
git submodule status
uv run --locked python scripts/documentation/audit_readme_agents.py --strict
```

The last command is read-only apart from its reports under `output/`.

## Navigation

- [OpenGauss integration overview](README.md)
- [Agent documentation index](../README.md)
- [Repository agent contract](../../../AGENTS.md)
