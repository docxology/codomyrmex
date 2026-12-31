# OpenFang — Agent Operating System

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: August 2026

**Module**: `codomyrmex.agents.openfang` | **Category**: CLI-based | **Last Updated**: March 2026

## Overview

Security-conscious agent operating system built in Rust. Wraps the openfang binary via subprocess. The tracked `vendor/openfang/` directory holds reference documentation only; it is not a git submodule. Install the binary with the upstream installer or clone `https://github.com/RightNow-AI/openfang` and pass that checkout as `vendor_dir` to `build_from_source()`/`build_and_install()`. Features hands management and sandboxed execution.

**Upstream**: [openfang](https://github.com/RightNow-AI/openfang)

## Key Classes

| Class | Purpose |
| :--- | :--- |
| `OpenFangRunner` | Core runner wrapping the Rust binary |
| `OpenFangConfig` | Configuration dataclass |
| `HandsManager` | Manages openfang 'hands' (tool capabilities) |
| `OpenFangError` | Base exception |
| `OpenFangNotInstalledError` | Binary not found |
| `OpenFangTimeoutError` | Execution timeout |
| `OpenFangBuildError` | Build from source error |
| `OpenFangConfigError` | Configuration validation error |

## Installation

```bash
curl -fsSL https://openfang.sh/install.sh | sh
# or build from a local clone of upstream:
# git clone https://github.com/RightNow-AI/openfang /path/to/openfang
uv run python -c "from codomyrmex.agents.openfang.update import build_and_install; build_and_install(vendor_dir='/path/to/openfang')"
```

## Configuration

Binary auto-detected via `shutil.which('openfang')`. `HAS_OPENFANG` flag reports availability.

## Usage

```python
from codomyrmex.agents.openfang import OpenFangRunner

client = OpenFangRunner()
```

## Source Module

Source: [`src/codomyrmex/agents/openfang/`](../../../src/codomyrmex/agents/openfang/)

## Navigation

- **Parent**: [docs/agents/](../README.md)
- **Source**: [src/codomyrmex/agents/openfang/](../../../src/codomyrmex/agents/openfang/)
- **Project Root**: [README.md](../../../README.md)

## Related Documents

- **Agents**: [AGENTS.md](AGENTS.md)
- **Spec**: `SPEC.md` is inherited from the nearest parent scope.
