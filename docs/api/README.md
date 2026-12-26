# API reference — codomyrmex

`docs/api/index.md` is generated from the `codomyrmex` package source under
`src/codomyrmex/` by `scripts/build_api_docs.py --write` using the Python AST (no
imports required). Never hand-edit the generated index; verify freshness with:

```bash
python scripts/build_api_docs.py --check
```

The generator lists every module file, public top-level functions, classes,
and public methods with signatures and docstring summaries.

## Additional interfaces and references

- Entry points and scripts: scripts/ (manuscript, audits, validation, CLI tooling); `codomyrmex` console script
- Repository guides: docs/index.md, mkdocs.yml, docs/modules/, docs/reference/, docs/api/
- Related documentation: [../documentation-index.md](../documentation-index.md) and [../manuscript/README.md](../manuscript/README.md)
