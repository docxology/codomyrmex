# Migration — Functional Specification

**Version**: v1.3.0 | **Status**: Active | **Last Updated**: May 2026

## Overview

The migration submodule provides two independent migration systems: a callable-based step runner (`MigrationRunner`) for programmatic migrations with rollback, and a SQL-based lifecycle manager (`MigrationManager`) for database schema migrations with tracking, dependency resolution, and dry-run support. A `DataMigrator` pipeline handles record-level data transformations.

## Architecture

```text
migration/
  models.py            -- MigrationStep, Migration, MigrationResult, MigrationStatus,
                          MigrationDirection, DataTransformer (ABC), FieldRenameTransformer,
                          FieldTypeTransformer, CompositeTransformer
  executor.py          -- MigrationRunner, DataMigrator
  _db_connector.py     -- DatabaseConnector and driver transaction handling
  migration_manager.py -- MigrationManager, run_migrations
  __init__.py          -- Re-exports
```

Two parallel class hierarchies:

- **Step-based** (models.py + executor.py): `Migration` holds ordered `MigrationStep` instances with `up_fn`/`down_fn` callables. `MigrationRunner` executes them sequentially.
- **SQL-based** (migration_manager.py): `MigrationManager` uses `DatabaseConnector` for SQL execution, tracks applied migrations in a `_migrations` database table and JSON files, and supports dependency checking.

## Key Classes

### MigrationRunner

| Method | Signature | Behaviour |
| --- | --- | --- |
| `__init__` | `()` | Initialises empty completed list with `threading.Lock` |
| `run` | `(migration, direction=UP) -> MigrationResult` | Executes steps sequentially; stops on first `False` return; thread-safe completed tracking |
| `rollback` | `(migration) -> MigrationResult` | Delegates to `run` with `direction=DOWN` |
| `get_completed` | `() -> list[str]` | Returns list of completed migration IDs |
| `is_completed` | `(migration_id: str) -> bool` | Checks if a migration has been completed |

### DataMigrator

| Method | Signature | Behaviour |
| --- | --- | --- |
| `__init__` | `()` | Initialises empty transformer list |
| `add_transformer` | `(transformer: DataTransformer) -> DataMigrator` | Appends transformer; returns self for chaining |
| `migrate` | `(data: list[dict]) -> list[dict]` | Applies `CompositeTransformer` to each record |
| `migrate_single` | `(record: dict) -> dict` | Applies `CompositeTransformer` to one record |

### MigrationManager

| Method | Signature | Behaviour |
| --- | --- | --- |
| `__init__` | `(workspace_dir=None, database_url=None)` | Opens the manager-owned connection and initializes tracking on first database use |
| `create_migration` | `(name, description, sql, rollback_sql=None, dependencies=None) -> Migration` | Writes a JSON definition |
| `apply_migration` | `(migration_id, dry_run=False) -> MigrationResult` | Checks the saved definition and dependencies, then applies and tracks one migration unless previewing |
| `rollback_migration` | `(migration_id) -> MigrationResult` | Verifies all applied definitions and dependencies before undoing the requested migration |
| `load_migrations_from_directory` | `() -> None` | Reloads definitions from the workspace |
| `apply_pending_migrations` | `() -> list[MigrationResult]` | Applies pending migrations in ID order, stopping on failure |
| `list_migrations` | `() -> list[dict]` | Reports status from a single database snapshot when connected |

### DatabaseConnector

| Method | Signature | Behaviour |
| --- | --- | --- |
| `__init__` | `(database_url: str)` | Selects SQLite, PostgreSQL or MySQL and its DB-API marker |
| `connect` | `() -> None` | Opens the selected connection |
| `execute` | `(sql, params=None) -> tuple[int, cursor]` | Executes one statement with optional bound values |
| `execute_script` | `(sql_script: str) -> tuple[int, int]` | Returns affected rows and executed statement count |
| `disconnect` | `() -> None` | Closes the connection |

## Data Models

### MigrationStep

Fields: `id` (str), `name` (str), `description` (str), `up_fn` (Callable | None), `down_fn` (Callable | None), `dependencies` (list[str]).

### MigrationResult

Fields: `migration_id` (str), `status` (MigrationStatus), `started_at` (datetime), `completed_at` (datetime | None), `steps_completed` (int), `steps_total` (int), `error` (str | None). Properties: `progress` (float 0.0-1.0), `duration_seconds` (float).

### MigrationStatus (Enum)

`PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, `ROLLED_BACK`

### MigrationDirection (Enum)

`UP`, `DOWN`

### Transformer Classes

| Class | Constructor | `transform` Behaviour |
| --- | --- | --- |
| `FieldRenameTransformer` | `(mapping: dict[str, str])` | Renames dict keys per mapping; unmapped keys pass through |
| `FieldTypeTransformer` | `(conversions: dict[str, type])` | Casts field values to target types; logs warning on failure |
| `CompositeTransformer` | `(transformers: list[DataTransformer])` | Applies transformers in sequence |

## Dependencies

- **Standard library**: `threading`, `datetime`, `json`, `uuid`, `pathlib`, `sqlite3`
- **Internal**: `codomyrmex.exceptions.CodomyrmexError`, `codomyrmex.logging_monitoring`
- **Optional external**: `psycopg2` (PostgreSQL), `pymysql` (MySQL)

## Constraints

- `MigrationRunner` and `MigrationManager` are independent systems; they do not share state or tracking.
- The SQL manager locks the tracking table for validation, execution and tracking in one transaction per mutation. SQLite and PostgreSQL support transactional schema changes. MySQL supports simple InnoDB data changes only. See [supported scripts, ordering and recovery](../API_SPECIFICATION.md#migrationmanager).
- `_migrations` is authoritative for application state. The JSON definitions supply executable SQL and dependencies. Local history is informational.
- `DataMigrator` creates a new `CompositeTransformer` instance per `migrate` / `migrate_single` call.

## Error Handling

- `MigrationRunner` catches all exceptions during step execution and sets `MigrationResult.status = FAILED` with the error message.
- `FieldTypeTransformer` logs `ValueError` / `TypeError` as warnings and leaves the field unchanged.
- `MigrationManager` raises `CodomyrmexError` for unsafe preconditions. Already-applied requests succeed without repeating SQL. Execution failures return unsuccessful results.
- `DatabaseConnector` raises `CodomyrmexError` for unsupported database URL schemes.

## Navigation

- **Self**: `SPEC.md`
- **Parent**: [../README.md](../README.md)
- **Readme**: [README.md](README.md)
- **Agents**: [AGENTS.md](AGENTS.md)
- **Repository Root**: [README.md](../../../../README.md)
