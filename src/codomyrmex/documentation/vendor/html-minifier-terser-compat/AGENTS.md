# Codomyrmex Agents — src/codomyrmex/documentation/vendor/html-minifier-terser-compat

**Version**: 1.0.0 | **Status**: Active | **Last Updated**: January 2027

## Purpose

Preserve the CommonJS API expected by the documentation build while using the
maintained `html-minifier` implementation rather than the unmaintained
`html-minifier-terser` package.

## Active Components

- `index.cjs` — Option-translation adapter and asynchronous `minify` export.
- `package.json` — Shim metadata with a pinned `html-minifier` dependency.

## Operating Contracts

- Keep the exported CommonJS surface compatible with Docusaurus bundler and
  `html-webpack-plugin` callers.
- Pin the maintained minifier version and keep the documentation build green.
- Do not add network access or install scripts to the shim.

## Key Files

- `AGENTS.md` - Agent coordination and navigation
- `README.md` - Directory overview
- `index.cjs` - CommonJS compatibility implementation
- `package.json` - Package metadata and dependency pin

## Navigation Links

- **📁 Parent Directory**: [vendor](../README.md) - Parent directory documentation
- **🏠 Project Root**: ../../../../../README.md - Main project documentation
