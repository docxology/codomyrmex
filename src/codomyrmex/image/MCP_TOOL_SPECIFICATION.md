# image — MCP Tool Specification

## Overview

Lightweight image format introspection (local files). Auto-discovered from [`mcp_tools.py`](https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/image/mcp_tools.py). Category: `image`.

## Tool: `image_detect_format`

| Parameter | Type | Required | Description |
|:----------|:-----|:---------|:------------|
| `file_path` | string | Yes | Absolute path |

**Returns:** `status`, `format`, `file_path` (or `message` on error).

## Tool: `image_file_info`

| Parameter | Type | Required | Description |
|:----------|:-----|:---------|:------------|
| `file_path` | string | Yes | Absolute path |

**Returns:** `status`, `file_path`, `exists`, `size_bytes`, `extension`.

## Tool: `image_list_formats`

No parameters. **Returns:** `status`, `formats` (sorted identifiers).

## Navigation

- **Parent**: [codomyrmex](../README.md)
- **Repository**: [Project overview](https://github.com/docxology/codomyrmex/blob/main/README.md)
- **Documentation module**: [Documentation module guide](https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/documentation/README.md)
