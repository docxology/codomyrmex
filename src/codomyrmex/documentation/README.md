<!-- readme: curated -->

# Documentation package

`codomyrmex.documentation` provides documentation analysis, generation,
maintenance, MCP, and website-building components. Repository-wide editorial
policy lives outside this package under `docs/` and `scripts/documentation/`,
where `mkdocs build --strict` runs as the documentation gate. The site served at
`https://docxology.github.io/codomyrmex/` is this package's Docusaurus project,
built and deployed by `.github/workflows/documentation.yml`.

## Public boundary

Use public exports from `codomyrmex.documentation` and documented submodules.
The Docusaurus project under this package is the source of the published site;
its `build/` tree is generated output, not source, and is not edited by hand.

Key surfaces:

| Path | Role |
| :--- | :--- |
| `pai.py` | Documentation PAI metadata and module-doc helpers |
| `mcp_tools.py` | MCP-exposed documentation operations |
| `maintenance.py` | Package maintenance operations |
| `quality/` | Documentation quality models and checks |
| `education/` | Documentation education helpers |
| `scripts/` | Package-native scanners and generators |
| `docs/`, `src/`, `static/` | Docusaurus source, pages, and assets for the published site (generated output lands in `build/`) |
| `API_SPECIFICATION.md` | Public Python interface |
| `MCP_TOOL_SPECIFICATION.md` | MCP schemas and behavior |
| `SPEC.md` | Normative package design |
| `SECURITY.md` | Input, path, and generation safety |

## Local preview and assessment

The Docusaurus site is managed with **npm**: `package.json` and
`package-lock.json` are the authoritative manifest and lockfile, and the
documentation workflows run `npm ci`. Install dependencies with
`npm ci` in `src/codomyrmex/documentation/`; the stale Bun lockfile was retired
because it resolved Docusaurus and React below the manifest minimums.

From the repository root:

```bash
uv run --locked python -m codomyrmex.documentation.documentation_website assess
uv run --locked python -m codomyrmex.documentation.documentation_website start
uv run --locked python -m codomyrmex.documentation.documentation_website serve --open
```

`assess` prints the preview URL and a manual checklist without contacting a
server or opening a browser. The preview defaults to
`http://localhost:3000/codomyrmex/`; set `DOCS_HOST` and `DOCS_PORT` to select
the address for Python-launched previews. If the port is in use, set a free
`DOCS_PORT` before launching.

`start` runs the development server. `serve` previews an existing `build/` and
prints the checklist; `full_cycle` installs dependencies, builds, and then
serves. None opens a browser by default. Add `--open` to these commands, or to
`assess` with an already running server, to open the page only after the
loopback URL returns an HTML page. If the page does not become ready within
10 seconds, open the URL manually once ready. Direct package `start` and
`serve` scripts also leave browser opening disabled; pass Docusaurus `--host`
and `--port` arguments when using those scripts.

## Validation

From the repository root:

```bash
uv run --locked pytest -q tests/unit/documentation tests/integration/documentation
uv run --locked ruff check src/codomyrmex/documentation tests/unit/documentation
uv run --locked ty check --output-format concise src/codomyrmex/documentation
make docs-check
```

The package tests use real files and temporary directories; broad repository
rewrites are not test fixtures.

## Generation boundary

Package-native scripts include historical broad repair tools. Their presence
does not make them safe to run over a dirty checkout. Follow
[`scripts/AGENTS.md`](scripts/AGENTS.md), inspect current CLI behavior, and use
dry-run or check modes before any approved mutation.

The package-wide README/AGENTS hand-pass freeze prohibits broad apply runs.
Curated files must be preserved.

## Navigation

- [Agent instructions](AGENTS.md)
- [Functional specification](SPEC.md)
- [API specification](API_SPECIFICATION.md)
- [MCP tool specification](MCP_TOOL_SPECIFICATION.md)
- [Package script guidance](scripts/AGENTS.md)
- [Repository documentation guide](../../../docs/development/documentation.md)
- [Parent package](../README.md)
- [Repository root](../../../README.md)
