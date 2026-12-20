# skills - MCP Tool Specification

## Overview

The `skills` MCP tools discover YAML skills from local custom and upstream directories. Listing, searching, reading, and checking status work offline, even without an upstream checkout. Only an explicit `skills_sync` call clones or pulls upstream.

When both sources have a skill with the same category and name, the custom skill replaces the upstream skill. Within each source, `<category>/<name>/skill.yaml` takes precedence over `<category>/<name>.yaml`.

## Available Tools

### `skills_list`

**Description**: List locally available skills, optionally filtered by category.

**Parameters**:
```json
{
  "category": {
    "type": "string",
    "description": "Optional category filter",
    "required": false
  }
}
```

**Returns**: List of dictionaries with `category`, `name`, and `metadata`. `metadata.source` is `custom` or `upstream`. A category with no skills returns an empty list.

**Example**:
```json
{
  "tool": "skills_list",
  "parameters": {
    "category": "backend"
  }
}
```

### `skills_get`

**Description**: Read a specific local skill by category and name, preferring custom YAML.

**Parameters**:
```json
{
  "category": {
    "type": "string",
    "description": "Skill category",
    "required": true
  },
  "name": {
    "type": "string",
    "description": "Skill name",
    "required": true
  }
}
```

**Returns**: A skill data dictionary, or `null` if no skill was found. An empty YAML mapping (`{}`) is a valid skill and returns a dictionary with `_source`. A custom skill also includes `_upstream_available: true` when a valid upstream version exists.

**Example**:
```json
{
  "tool": "skills_get",
  "parameters": {
    "category": "backend",
    "name": "api-design"
  }
}
```

### `skills_search`

**Description**: Search local skills by category, name, description, patterns, or anti-patterns. Matching is case-insensitive and supports regular expressions. An invalid regular expression is treated as literal text. For an overridden skill, only the effective custom version is searched.

**Parameters**:
```json
{
  "query": {
    "type": "string",
    "description": "Search query",
    "required": true
  }
}
```

**Returns**: List of matching skills with `category`, `name`, `data`, and `metadata`. `data` is the effective skill; `metadata.source` identifies its local source. No matches return an empty list.

**Example**:
```json
{
  "tool": "skills_search",
  "parameters": {
    "query": "authentication"
  }
}
```

### `skills_sync`

**Description**: Explicitly clone the upstream vibeship-spawner-skills repository or pull updates to an existing checkout. This is the only skills tool that contacts upstream.

**Parameters**:
```json
{
  "force": {
    "type": "boolean",
    "description": "Force re-clone even if directory exists",
    "required": false,
    "default": false
  }
}
```

**Returns**: `success` and `upstream_status`.

**Example**:
```json
{
  "tool": "skills_sync",
  "parameters": {
    "force": false
  }
}
```

### `skills_add_custom`

**Description**: Write a local custom skill that overrides upstream. Does not clone or sync.

**Parameters**:
```json
{
  "category": {
    "type": "string",
    "description": "Skill category",
    "required": true
  },
  "name": {
    "type": "string",
    "description": "Skill name",
    "required": true
  },
  "skill_data": {
    "type": "object",
    "description": "Skill data dictionary",
    "required": true
  }
}
```

**Returns**: `success`, `category`, and `name`.

**Example**:
```json
{
  "tool": "skills_add_custom",
  "parameters": {
    "category": "my-category",
    "name": "my-skill",
    "skill_data": {
      "description": "My custom skill",
      "patterns": []
    }
  }
}
```

### `skills_get_categories`

**Description**: List locally available skill categories in sorted order.

**Parameters**: None

**Returns**: List of category names.

**Example**:
```json
{
  "tool": "skills_get_categories",
  "parameters": {}
}
```

### `skills_get_upstream_status`

**Description**: Inspect the local upstream checkout without cloning or syncing.

**Parameters**: None

**Returns**: Status dictionary with `exists`, `is_git_repo`, `branch`, `has_changes`, and `last_commit`. A missing upstream directory has `exists: false`. A directory can exist without being a Git checkout.

**Example**:
```json
{
  "tool": "skills_get_upstream_status",
  "parameters": {}
}
```

## Tool Registration

The tools are discoverable in the `skills` MCP category. Local discovery does not require initializing or syncing a `SkillsManager` first.

## Related Documentation

- [Module README](./README.md)
- [API Specification](./AGENTS.md)
- [Functional Specification](./SPEC.md)



## Navigation Links

- **Parent**: [Project Overview](../README.md)
- **Module Index**: [All Agents](../../AGENTS.md)
- **Documentation**: [Reference Guides](../../../docs/README.md)
- **Home**: [Root README](../../../README.md)
