# OpenGauss integration

OpenGauss is a separate project. This revision has no OpenGauss entry in
[`.gitmodules`](../../../.gitmodules) and does not ship the `gauss` CLI.
The former `src/codomyrmex/agents/open_gauss/` location is historical; a
clean checkout does not populate it.

## Boundary

The [referenced upstream revision](https://github.com/docxology/OpenGauss/tree/f87633900ae185b8037bf451a914fe7eeae1eb08)
documents a separate CLI and Lean project workflows. Consult its
[README](https://github.com/docxology/OpenGauss/blob/f87633900ae185b8037bf451a914fe7eeae1eb08/README.md)
and [package metadata](https://github.com/docxology/OpenGauss/blob/f87633900ae185b8037bf451a914fe7eeae1eb08/pyproject.toml)
for installation, versioning and test requirements. Codomyrmex package tests
are not evidence for a separate OpenGauss installation.

## Navigation

- [Agent documentation index](../README.md)
- [Repository agent contract](../../../AGENTS.md)
