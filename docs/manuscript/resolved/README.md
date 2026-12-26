# Resolved manuscript sections — codomyrmex

This directory is the token-free hydrated manuscript mirror for the docxology
public-repository standard renderer. The authoritative template sources remain
the top-level `docs/manuscript/[0-9]*.md` files and their `{{TOKEN}}` markers
are hydrated by `scripts/z_generate_manuscript_variables.py` from live code and
configuration evidence.

- Do not hand-edit files in this directory.
- Regenerate with `scripts/z_generate_manuscript_variables.py` and refresh the
  token-free mirror from its hydrated output.
- `docs/manuscript/config.yaml` lists these files in its ordered `files` list.
- Follow [`../AGENTS.md`](../AGENTS.md) for manuscript editing rules.

See [`../../../docs/guides/manuscript-rendering.md`](../../guides/manuscript-rendering.md)
for validation and offline render commands.
