# Search -- Technical Specification

**Version**: v1.1.9 | **Status**: Active | **Last Updated**: March 2026

## Functional Requirements

### FR-1: Core Functionality
- The module shall provide search capabilities as described in the module docstring.
- The module shall export 11 public symbols via `__all__`.

### FR-2: MCP Integration
- The module shall expose 3 MCP tools for agent consumption.

## Interface Contracts

### MCP Tool Signatures

- `search_documents()`
- `search_index_query()`
- `search_fuzzy()`

## Non-Functional Requirements

### NFR-1: Zero-Mock Testing
- All tests follow the Zero-Mock policy -- no unittest.mock, MagicMock, or monkeypatch.

### NFR-2: Explicit Failure
- All failures shall raise exceptions; no silent fallbacks or placeholder returns.

## Navigation

- **Source**: [src/codomyrmex/search/](https://github.com/docxology/codomyrmex/tree/main/src/codomyrmex/search)
- **Extended README**: [README.md](extended_readme.md)
- **AGENTS**: [AGENTS.md](AGENTS.md)
- **Parent**: [All Modules](../README.md)
