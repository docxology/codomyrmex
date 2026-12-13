# Testing - MCP Tool Specification

This document specifies the Model Context Protocol (MCP) tools defined in `src/codomyrmex/testing/mcp_tools.py` via `@mcp_tool(category="testing")`. Registered tool names are namespaced with `codomyrmex.`.

## Tool Summary

| Tool | Purpose |
| :--- | :--- |
| `testing_generate_data` | Generate synthetic test data using a named strategy |
| `testing_list_strategies` | List supported test data generator strategy names |

---

## `codomyrmex.testing_generate_data`

Generate a list of synthetic test values using a named pure-Python generator strategy.

### Input

| Parameter | Type | Required | Default | Description |
| :--- | :--- | :---: | :---: | :--- |
| `strategy_type` | `string` | Yes | — | Strategy identifier: `"int"`, `"float"`, `"string"`, `"list"`, or `"dict"` |
| `count` | `integer` | No | `10` | Number of values to generate |
| `config` | `object or null` | No | `null` | Optional generator bounds dictionary (see strategy keys below) |

Supported `config` keys by `strategy_type`:

- `int`: `min_val` (default `0`), `max_val` (default `100`)
- `float`: `min_val` (default `0.0`), `max_val` (default `1.0`)
- `string`: `min_length` (default `1`), `max_length` (default `20`)
- `list`: `min_length` (default `1`), `max_length` (default `5`); elements are generated with `IntGenerator(0, 10)`
- `dict`: `min_size` (default `1`), `max_size` (default `5`); keys use `StringGenerator(min_length=3, max_length=10)` and values use `IntGenerator(0, 100)`

### Output

Returns a `list` of `count` generated values matching the selected strategy. Raises `ValueError` if `strategy_type` is not one of the supported identifiers.

---

## `codomyrmex.testing_list_strategies`

Return the supported generator strategy identifiers.

### Input

No parameters.

### Output

Returns `list[str]`: `["int", "float", "string", "list", "dict"]`.

For details on programmatic usage of the testing utilities, see `README.md` and `API_SPECIFICATION.md`.

## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../../docs/README.md)
- **Repository**: [Project overview](https://github.com/docxology/codomyrmex/blob/main/README.md)
- **Documentation module**: [Documentation module guide](https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/documentation/README.md)
