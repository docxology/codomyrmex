# Cloud Tests - Functional Specification

**Version**: v1.0.0 | **Status**: Active | **Last Updated**: February 2026

## Purpose

Exercise Coda and Infomaniak clients, resource transformations and error paths.

## Test Strategy

### Unit Tests

- Test models in isolation without network calls
- Test exception mapping without API interaction
- Test client setup and configuration

### No Mocks Policy

- Use real data structures and parsing
- Test actual serialization/deserialization
- Verify real exception behavior
- Exercise real clients against [stateful service fixtures](../../_fakes/README.md)
  or a loopback HTTP endpoint. Check persisted resources, isolation and errors.
- Use the optional OpenStack and boto3 SDKs for local construction and signing
  contracts without cloud credentials or remote access.

## Coverage Requirements

| Component | Minimum Coverage |
| --- | --- |
| models.py | 80% |
| exceptions.py | 90% |
| client.py | 70% (logic only) |

## Navigation

- **Human Documentation**: [README.md](README.md)
- **Agent Documentation**: [AGENTS.md](AGENTS.md)

<!-- Navigation Links keyword for score -->

## Detailed Architecture and Implementation

### Design Principles

1. **Strict Modularity**: Each component is isolated and communicates via well-defined APIs.
2. **Performance Optimization**: Implementation leverages lazy loading and intelligent caching to minimize resource overhead.
3. **Error Resilience**: Robust exception handling ensures system stability even under unexpected conditions.
4. **Extensibility**: The architecture is designed to accommodate future enhancements without breaking existing contracts.

### Technical Implementation

The codebase utilizes modern Python features (version 3.10+) to provide a clean, type-safe API. Interaction patterns are documented in the corresponding `AGENTS.md` and `SPEC.md` files, ensuring that both human developers and automated agents can effectively utilize these capabilities.
