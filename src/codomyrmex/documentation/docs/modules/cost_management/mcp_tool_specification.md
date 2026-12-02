# cost_management — MCP Tool Specification

## Overview

Budget and cost summaries. Auto-discovered from [`mcp_tools.py`](https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/cost_management/mcp_tools.py). Category: `cost_management`.

## Tool: `get_cost_summary`

| Parameter | Type | Default | Description |
|:----------|:-----|:--------|:------------|
| `period_str` | string | `MONTHLY` | `DAILY`, `WEEKLY`, `MONTHLY`, `YEARLY`, or `ALL` |

**Returns:** `total`, `by_category`, `by_resource`, `period`, or error envelope.

## Tool: `check_budgets`

No parameters. **Returns:** `budgets` (utilization list), `alerts`.

## FastMCP registration

[`register_mcp_tools`](https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/cost_management/mcp_tools.py) also exposes `mcp_get_cost_summary` and `mcp_check_budgets` wrapping the same functions.

## Navigation

- **Parent**: [codomyrmex](../README.md)
- **Repository**: [Project overview](https://github.com/docxology/codomyrmex/blob/main/README.md)
- **Documentation module**: [Documentation module guide](https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/documentation/README.md)
