# Codomyrmex Agents — src/codomyrmex/documentation/vendor

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: January 2027

## Purpose

Hold local compatibility shims for documentation build dependencies that are not
maintained upstream.

## Active Components

- `html-minifier-terser-compat/` — CommonJS shim around maintained `html-minifier`.

## Operating Contracts

- Keep shims dependency-minimal and pinned to reviewed versions.
- Do not add runtime package code here beyond documentation build compatibility.
- Keep the shim package and its documentation aligned with the documentation
  build's required CommonJS API.

## Key Files

- `AGENTS.md` - Agent coordination and navigation
- `README.md` - Directory overview

## Navigation Links

- **📁 Parent Directory**: [documentation](../README.md) - Parent directory documentation
- **🏠 Project Root**: ../../../../README.md - Main project documentation
