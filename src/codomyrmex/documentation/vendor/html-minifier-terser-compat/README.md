# html-minifier-terser compatibility shim

**Version**: 1.0.0 | **Status**: Active | **Last Updated**: January 2027

## Overview

CommonJS compatibility package that keeps the `html-minifier-terser` API used by
Docusaurus and `html-webpack-plugin` while delegating minification to the
maintained `html-minifier` package.

## Directory Contents

- `index.cjs` — CommonJS adapter that translates legacy minifier options and
  exports the asynchronous `minify` function.
- `package.json` — Shim metadata and pinned `html-minifier` dependency.

## Navigation

- **Parent Directory**: [vendor](../README.md)
- **Project Root**: ../../../../../README.md

## Related Documents

- **Agents**: [AGENTS.md](AGENTS.md)
