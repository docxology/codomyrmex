# Manuscript rendering — codomyrmex

The manuscript has 22 section sources containing `{{TOKEN}}` markers hydrated by `scripts/z_generate_manuscript_variables.py` (with the pinned template revision contract in `docs/manuscript/config.yaml`); `config.yaml` lists the token-free hydrated sections under `docs/manuscript/resolved/` for the standard renderer.

## Commands

```bash
python scripts/render_manuscript.py --root . --validate-only
python scripts/render_manuscript.py --root . --formats md,html
python scripts/render_manuscript.py --root . --check
```

- `--validate-only` checks `config.yaml` metadata, the non-empty ordered
  `files` list, and that every listed section exists inside
  `docs/manuscript/` with no `{{token}}` or `<<TOKEN>>` placeholders.
- Rendering writes `output/manuscript/_combined_manuscript.md`,
  `output/manuscript/manuscript.html`, and a deterministic
  `output/manuscript/render_manifest.json` with SHA-256 digests. The output
  directory is regenerable and normally ignored by git.
- `--check` fails when sources or rendered outputs differ from the manifest.
