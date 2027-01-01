#!/usr/bin/env python3
"""Migration Management Module for Codomyrmex Database Management.

This module provides database migration management, schema versioning,
and migration execution capabilities with support for SQLite, PostgreSQL,
and transactional MySQL data changes.
"""

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

from codomyrmex.exceptions import CodomyrmexError
from codomyrmex.logging_monitoring import get_logger

from ._db_connector import DatabaseConnector

logger = get_logger(__name__)

__all__ = [
    "DatabaseConnector",
    "Migration",
    "MigrationManager",
    "MigrationResult",
    "run_migrations",
]

_TRACKING_VERSION = "v1:"


def _definition_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A later member must not overwrite an earlier dependency list."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate migration definition field")
    return result


@dataclass
class Migration:
    """Database migration definition."""

    id: str
    name: str
    description: str
    sql: str
    rollback_sql: str | None = None
    dependencies: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    applied_at: datetime | None = None
    status: str = "pending"  # "pending", "applied", "failed", "rolled_back"
    checksum: str = ""

    def __post_init__(self):
        """Calculate checksum for migration SQL."""
        if not self.checksum:
            self.checksum = hashlib.sha256(self.sql.encode()).hexdigest()[:16]


def _tracking_checksum(migration: Migration) -> str:
    """Bind rollback to the applied definition, independent of the JSON checksum."""
    payload = json.dumps(
        [migration.id, migration.dependencies, migration.sql, migration.rollback_sql],
        separators=(",", ":"),
    )
    # The version tag and SHA-224 hex digest fit the existing VARCHAR(64).
    return _TRACKING_VERSION + hashlib.sha224(payload.encode()).hexdigest()


def _rollback_time(key: str, value: object) -> datetime:
    """Accept driver datetimes and full SQL or ISO timestamps to microseconds."""
    try:
        # fromisoformat alone accepts dates, arbitrary separators and excess
        # precision that could silently turn distinct instants into a tie.
        if isinstance(value, str) and re.fullmatch(
            r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?"
            r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?",
            value,
            re.ASCII,
        ):
            value = datetime.fromisoformat(value)
        if not isinstance(value, datetime):
            raise ValueError("Expected a complete timestamp")
        return value.astimezone(UTC) if value.tzinfo is not None else value
    except (ValueError, OverflowError) as exc:
        raise CodomyrmexError(f"Invalid applied_at for migration: {key}") from exc


@dataclass(frozen=True)
class _TrackingRecord:
    applied_at: datetime | str | None
    checksum: str | None


def _latest_ids_by_time(
    applied: dict[str, _TrackingRecord],
    definitions: dict[str, Migration] | None = None,
) -> list[str]:
    """Keep database insertion order among migrations at the latest instant."""
    times = {key: _rollback_time(key, row.applied_at) for key, row in applied.items()}
    try:
        latest = max(times.values())
    except TypeError as exc:
        raise CodomyrmexError(
            "Cannot compare applied_at timestamps with and without time zones"
        ) from exc
    if definitions is not None and any(
        times[dependency] > times[key]
        for key, definition in definitions.items()
        for dependency in definition.dependencies
    ):
        raise CodomyrmexError("Recorded applied_at order contradicts dependencies")
    return [key for key, timestamp in times.items() if timestamp == latest]


def _latest_applied_id(
    applied: dict[str, _TrackingRecord],
    definitions: dict[str, Migration],
    *,
    use_rowid: bool,
) -> str:
    """Choose only from the same verified snapshot used for the rollback."""
    if len(applied) == 1:
        return next(iter(applied))
    latest = _latest_ids_by_time(applied, definitions)
    if use_rowid:
        return latest[0]
    candidates = set(latest)
    for definition in definitions.values():
        candidates.difference_update(definition.dependencies)
    if len(candidates) != 1:
        raise CodomyrmexError("Ambiguous rollback order for applied migrations")
    return candidates.pop()


@dataclass
class MigrationResult:
    """Result of a migration execution."""

    migration_id: str
    success: bool
    execution_time: float
    error_message: str | None = None
    rows_affected: int = 0
    statements_executed: int = 0


class MigrationManager:
    """Database migration management system."""

    MIGRATION_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS _migrations (
        id VARCHAR(255) PRIMARY KEY,
        name VARCHAR(255) NOT NULL,
        description TEXT,
        checksum VARCHAR(64),
        applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        execution_time_ms INTEGER,
        status VARCHAR(50) DEFAULT 'applied'
    )
    """

    def __init__(
        self, workspace_dir: str | None = None, database_url: str | None = None
    ):
        """Initialize migration manager."""
        self.workspace_dir = Path(workspace_dir) if workspace_dir else Path.cwd()
        self.migrations_dir = self.workspace_dir / "migrations"
        self.migration_history_dir = self.workspace_dir / "migration_history"
        self._ensure_directories()
        self._migrations: dict[str, Migration] = {}
        self._undeclared_dependencies: set[str] = set()
        self._applied_migrations: dict[str, MigrationResult] = {}
        self._database_url = database_url
        self._connector: DatabaseConnector | None = None

    def _ensure_directories(self):
        """Ensure required directories exist."""
        self.migrations_dir.mkdir(parents=True, exist_ok=True)
        self.migration_history_dir.mkdir(parents=True, exist_ok=True)

    def set_database_url(self, database_url: str):
        """set the database URL for migrations."""
        self.close()
        self._database_url = database_url

    def _get_connector(self) -> DatabaseConnector:
        """Get or create database connector."""
        if not self._database_url:
            raise CodomyrmexError(
                "Database URL not set. Call set_database_url() first."
            )
        if self._connector is None:
            connector = DatabaseConnector(self._database_url)
            try:
                connector.connect()
                self._ensure_migration_table(connector)
            except BaseException:
                connector.disconnect()
                raise
            self._connector = connector
        return self._connector

    def _ensure_migration_table(self, connector: DatabaseConnector) -> None:
        """Ensure migration tracking table exists."""
        schema = self.MIGRATION_TABLE_SQL
        if connector.database_type == "mysql":
            # Existing tables keep their configured precision.
            schema = schema.replace(
                "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
                "TIMESTAMP(6) DEFAULT CURRENT_TIMESTAMP(6)",
            )
            schema += " ENGINE=InnoDB"
        connector.execute(schema)
        connector.commit()

    def load_migrations_from_directory(self):
        """Load all migrations from the migrations directory."""
        self._migrations.clear()
        self._undeclared_dependencies.clear()
        self._migrations, self._undeclared_dependencies = (
            self._read_migration_definitions()
        )
        logger.info(
            "Loaded %s migrations from %s", len(self._migrations), self.migrations_dir
        )

    def _read_migration_definitions(
        self,
    ) -> tuple[dict[str, Migration], set[str]]:
        """Read definitions and identify legacy files with no dependency list."""
        loaded: dict[str, Migration] = {}
        undeclared: set[str] = set()
        for migration_file in sorted(self.migrations_dir.glob("*.json")):
            try:
                with migration_file.open(encoding="utf-8") as f:
                    data = json.load(f, object_pairs_hook=_definition_object)
                if not isinstance(data, dict) or not isinstance(data.get("sql"), str):
                    raise ValueError("Expected a migration definition with SQL")
                if not isinstance(data.get("id"), str) or not data["id"]:
                    raise ValueError("Expected a migration ID")
                if data.get("rollback_sql") is not None and not isinstance(
                    data["rollback_sql"], str
                ):
                    raise ValueError("Expected rollback SQL text")
                dependencies = data.get("dependencies", [])
                if not isinstance(dependencies, list) or not all(
                    isinstance(dep, str) and dep for dep in dependencies
                ):
                    raise ValueError("Expected a list of migration IDs")
                migration = Migration(
                    id=data["id"],
                    name=data["name"],
                    description=data.get("description", ""),
                    sql=data["sql"],
                    rollback_sql=data.get("rollback_sql"),
                    dependencies=dependencies,
                    created_at=datetime.fromisoformat(
                        data.get("created_at", datetime.now().isoformat())
                    ),
                    status=data.get("status", "pending"),
                    checksum=data.get("checksum", ""),
                )
                if migration.id in loaded:
                    raise CodomyrmexError(f"Duplicate migration ID: {migration.id}")
                loaded[migration.id] = migration
                if "dependencies" not in data:
                    undeclared.add(migration.id)
            except (ValueError, KeyError, TypeError) as e:
                logger.warning("Failed to load migration %s: %s", migration_file, e)
        return loaded, undeclared

    def _serialize_migration(self, migration: "Migration") -> dict[str, Any]:
        """Serialize a migration to a JSON-safe dict."""
        return {
            "id": migration.id,
            "name": migration.name,
            "description": migration.description,
            "sql": migration.sql,
            "rollback_sql": migration.rollback_sql,
            "dependencies": migration.dependencies,
            "created_at": migration.created_at.isoformat(),
            "status": migration.status,
            "checksum": migration.checksum,
        }

    def create_migration(
        self,
        name: str,
        description: str,
        sql: str,
        rollback_sql: str | None = None,
        dependencies: list[str] | None = None,
    ) -> "Migration":
        """Create a new migration and persist it to disk."""
        migration_id = f"migration_{int(time.time())}_{name.replace(' ', '_').lower()}"
        migration = Migration(
            id=migration_id,
            name=name,
            description=description,
            sql=sql,
            rollback_sql=rollback_sql,
            dependencies=list(dependencies or ()),
        )
        self._migrations[migration_id] = migration
        self._undeclared_dependencies.discard(migration_id)
        migration_file = self.migrations_dir / f"{migration_id}.json"
        with open(migration_file, "w") as f:
            json.dump(self._serialize_migration(migration), f, indent=2)
        logger.info("Created migration: %s", migration_id)
        return migration

    @staticmethod
    def _tracking_rows(
        connector: DatabaseConnector, *, lock: bool = False
    ) -> dict[str, _TrackingRecord]:
        """Account for every row. Only deletion represents an inactive migration."""
        sql = "SELECT id, applied_at, checksum, status FROM _migrations"
        if connector.database_type == "sqlite":
            sql += " ORDER BY rowid DESC"
        elif lock and connector.database_type == "mysql":
            sql += " FOR UPDATE"
        _, cursor = connector.execute(sql)
        applied: dict[str, _TrackingRecord] = {}
        for key, timestamp, checksum, status in cursor.fetchall():
            if not isinstance(key, str) or not key or key in applied:
                raise CodomyrmexError("Missing or duplicate migration tracking ID")
            if status != "applied":
                raise CodomyrmexError(f"Unknown tracking status for migration: {key}")
            applied[key] = _TrackingRecord(timestamp, checksum)
        return applied

    def _read_tracking(self) -> dict[str, _TrackingRecord]:
        """Close the read transaction before returning a status snapshot."""
        if not self._database_url:
            return {}
        connector = self._get_connector()
        with connector.migration_transaction(write=False):
            return self._tracking_rows(connector)

    def _matching_definition(
        self, key: str, saved: dict[str, Migration], undeclared: set[str]
    ) -> Migration:
        """Return a private copy, never the mutable object returned to a caller."""
        if key not in self._migrations or key not in saved:
            raise CodomyrmexError(f"Missing definition for migration: {key}")
        live = self._migrations[key]
        definition = saved[key]
        if (
            live.id != key
            or live.dependencies != definition.dependencies
            or live.sql != definition.sql
            or live.rollback_sql != definition.rollback_sql
            or (key in undeclared) != (key in self._undeclared_dependencies)
        ):
            raise CodomyrmexError(
                f"Definition changed for migration: {key}. Restore and reload it."
            )
        return definition

    def _verified_definitions(
        self, applied: dict[str, _TrackingRecord]
    ) -> dict[str, Migration]:
        """Verify every applied definition and dependency against this database."""
        saved, undeclared = self._read_migration_definitions()
        verified = {}
        for key, row in applied.items():
            definition = self._matching_definition(key, saved, undeclared)
            if key in undeclared:
                raise CodomyrmexError(
                    f"Missing dependencies for applied migration: {key}"
                )
            if not isinstance(row.checksum, str) or not row.checksum.startswith(
                _TRACKING_VERSION
            ):
                raise CodomyrmexError(
                    f"Cannot verify applied definition for migration: {key}. "
                    "Recover from a verified backup before rollback."
                )
            if _tracking_checksum(definition) != row.checksum:
                raise CodomyrmexError(
                    f"Definition changed for applied migration: {key}. "
                    "Restore the original definition and reload before rollback."
                )
            unresolved = set(definition.dependencies) - applied.keys()
            if unresolved:
                raise CodomyrmexError(
                    f"Unapplied dependencies for migration {key}: "
                    + ", ".join(sorted(unresolved))
                )
            verified[key] = definition
        return verified

    def _record_applied(
        self,
        connector: DatabaseConnector,
        migration: Migration,
        execution_time: float,
        checksum: str | None,
        before: dict[str, _TrackingRecord],
    ) -> datetime:
        """Write and verify one record while the migration can still be undone."""
        markers = ", ".join([connector.placeholder] * 5)
        timestamp = {
            "sqlite": "CURRENT_TIMESTAMP",
            "postgresql": "statement_timestamp() AT TIME ZONE 'UTC'",
            "mysql": "CURRENT_TIMESTAMP(6)",
        }[connector.database_type]
        count, _ = connector.execute(
            "INSERT INTO _migrations "
            "(id, name, description, checksum, execution_time_ms, status, applied_at) "
            f"VALUES ({markers}, 'applied', {timestamp})",
            (
                migration.id,
                migration.name,
                migration.description,
                checksum,
                int(execution_time * 1000),
            ),
        )
        after = self._tracking_rows(connector, lock=True)
        added = after.get(migration.id)
        if (
            count != 1
            or added is None
            or added.checksum != checksum
            or after != {**before, migration.id: added}
        ):
            raise CodomyrmexError("Failed to verify migration tracking insert")
        latest = _latest_ids_by_time(after)
        if migration.id not in latest or (
            connector.database_type == "sqlite" and latest[0] != migration.id
        ):
            raise CodomyrmexError("New applied_at precedes an earlier migration")
        return _rollback_time(migration.id, added.applied_at)

    def apply_migration(
        self, migration_id: str, dry_run: bool = False
    ) -> "MigrationResult":
        """Apply one saved definition and its tracking record atomically."""
        if migration_id not in self._migrations:
            raise CodomyrmexError(f"Migration not found: {migration_id}")
        live = self._migrations[migration_id]
        if dry_run and not self._database_url:
            self._definition_for_apply(migration_id, {})
            return MigrationResult(migration_id, True, 0.0, "Dry run - not executed")
        connector = self._get_connector()
        start_time = None
        try:
            with connector.migration_transaction(write=not dry_run):
                applied = self._tracking_rows(connector, lock=not dry_run)
                if migration_id in applied:
                    return MigrationResult(migration_id, True, 0.0, "Already applied")
                migration, checksum = self._definition_for_apply(migration_id, applied)
                if dry_run:
                    connector._migration_statements(migration.sql)
                    return MigrationResult(
                        migration_id, True, 0.0, "Dry run - not executed"
                    )
                start_time = time.monotonic()
                rows_affected, statements_executed = connector.execute_migration_script(
                    migration.sql
                )
                execution_time = time.monotonic() - start_time
                applied_at = self._record_applied(
                    connector, migration, execution_time, checksum, applied
                )
        except Exception as e:
            if start_time is None:
                raise
            live.status = "failed"
            logger.error("Failed to apply migration %s: %s", migration_id, e)
            return MigrationResult(
                migration_id, False, time.monotonic() - start_time, str(e)
            )

        migration.applied_at = applied_at
        migration.status = "applied"
        live.applied_at = applied_at
        live.status = "applied"
        result = MigrationResult(
            migration_id=migration_id,
            success=True,
            execution_time=execution_time,
            rows_affected=rows_affected,
            statements_executed=statements_executed,
        )
        self._applied_migrations[migration_id] = result
        # The database commit is authoritative even if local history is unavailable.
        try:
            self._save_migration_history(migration, result)
        except (OSError, TypeError, ValueError) as exc:
            logger.warning(
                "Migration %s committed but history failed: %s", migration_id, exc
            )
        logger.info(
            "Applied migration %s: %s stmts, %s rows in %.3fs",
            migration_id,
            statements_executed,
            rows_affected,
            execution_time,
        )
        return result

    def _definition_for_apply(
        self, migration_id: str, applied: dict[str, _TrackingRecord]
    ) -> tuple[Migration, str | None]:
        saved, undeclared = self._read_migration_definitions()
        migration = self._matching_definition(migration_id, saved, undeclared)
        for dependency in migration.dependencies:
            if dependency not in applied:
                raise CodomyrmexError(f"Dependency migration not applied: {dependency}")
        # Freeze the verification evidence before any migration SQL runs.
        checksum = None if migration_id in undeclared else _tracking_checksum(migration)
        return migration, checksum

    def rollback_migration(self, migration_id: str) -> "MigrationResult":
        """Roll back an explicitly named migration without removing prerequisites."""
        if not migration_id:
            raise CodomyrmexError("Migration ID required for explicit rollback")
        result = self._rollback(migration_id)
        if result is None:
            raise CodomyrmexError(f"Migration not applied: {migration_id}")
        return result

    def _rollback(self, migration_id: str | None = None) -> MigrationResult | None:
        """Select and roll back from one locked snapshot, including automatic down."""
        connector = self._get_connector()
        start_time = None
        try:
            with connector.migration_transaction(write=True):
                applied = self._tracking_rows(connector, lock=True)
                if not applied:
                    return None
                definitions = self._verified_definitions(applied)
                if migration_id is None:
                    migration_id = _latest_applied_id(
                        applied,
                        definitions,
                        use_rowid=connector.database_type == "sqlite",
                    )
                if migration_id not in applied:
                    raise CodomyrmexError(f"Migration not applied: {migration_id}")
                for key, definition in definitions.items():
                    if migration_id in definition.dependencies:
                        raise CodomyrmexError(
                            f"Applied migration {key} depends on {migration_id}"
                        )
                live = self._migrations[migration_id]
                rollback_sql = definitions[migration_id].rollback_sql
                if not rollback_sql:
                    raise CodomyrmexError(
                        f"No rollback SQL defined for migration: {migration_id}"
                    )
                start_time = time.monotonic()
                rows_affected, statements_executed = connector.execute_migration_script(
                    rollback_sql
                )
                count, _ = connector.execute(
                    f"DELETE FROM _migrations WHERE id = {connector.placeholder}",
                    (migration_id,),
                )
                del applied[migration_id]
                if count != 1 or self._tracking_rows(connector, lock=True) != applied:
                    raise CodomyrmexError("Failed to verify migration tracking delete")
        except Exception as e:
            if start_time is None:
                raise
            logger.error("Failed to rollback migration %s: %s", migration_id, e)
            return MigrationResult(
                f"rollback_{migration_id}", False, time.monotonic() - start_time, str(e)
            )

        live.status = "rolled_back"
        live.applied_at = None
        self._applied_migrations.pop(migration_id, None)
        logger.info("Rolled back migration %s", migration_id)
        return MigrationResult(
            migration_id=f"rollback_{migration_id}",
            success=True,
            execution_time=time.monotonic() - start_time,
            rows_affected=rows_affected,
            statements_executed=statements_executed,
        )

    def _save_migration_history(
        self, migration: "Migration", result: "MigrationResult"
    ):
        """Save migration result to history file."""
        history_file = self.migration_history_dir / f"{migration.id}_history.json"
        with open(history_file, "w") as f:
            json.dump(
                {
                    "migration_id": migration.id,
                    "name": migration.name,
                    "applied_at": migration.applied_at.isoformat()
                    if migration.applied_at
                    else None,
                    "success": result.success,
                    "execution_time": result.execution_time,
                    "rows_affected": result.rows_affected,
                    "statements_executed": result.statements_executed,
                    "error_message": result.error_message,
                },
                f,
                indent=2,
            )

    def get_migration_status(self, migration_id: str) -> dict[str, Any] | None:
        """Get status of a migration."""
        if migration_id not in self._migrations:
            return None
        return self._status(migration_id, self._read_tracking())

    def _status(
        self, migration_id: str, applied: dict[str, _TrackingRecord]
    ) -> dict[str, Any]:
        migration = self._migrations[migration_id]
        if migration.id != migration_id:
            raise CodomyrmexError(f"Definition changed for migration: {migration_id}")
        row = applied.get(migration_id)
        applied_at = row.applied_at if row is not None else None
        if isinstance(applied_at, str):
            applied_at = datetime.fromisoformat(applied_at)
        status = migration.status
        if row is not None:
            status = "applied"
        elif status == "applied" and self._database_url:
            status = "pending"
        return {
            "id": migration.id,
            "name": migration.name,
            "description": migration.description,
            "status": status,
            "applied_at": applied_at.isoformat() if applied_at is not None else None,
            "dependencies": migration.dependencies.copy(),
            "checksum": migration.checksum,
        }

    def list_migrations(self) -> list[dict[str, Any]]:
        """List all migrations from a single status snapshot."""
        applied = self._read_tracking()
        return [self._status(key, applied) for key in sorted(self._migrations)]

    def _pending_ids(self) -> list[str]:
        """Keep the original keys even if a caller edits a returned object."""
        pending = sorted(self._migrations.keys() - self._read_tracking().keys())
        for key in pending:
            if self._migrations[key].id != key:
                raise CodomyrmexError(f"Definition changed for migration: {key}")
        return pending

    def get_pending_migrations(self) -> list["Migration"]:
        """Get list of migrations that haven't been applied yet."""
        return [self._migrations[key] for key in self._pending_ids()]

    def apply_pending_migrations(self) -> list["MigrationResult"]:
        """Apply all pending migrations in order."""
        results = []
        for key in self._pending_ids():
            result = self.apply_migration(key)
            results.append(result)
            if not result.success:
                logger.warning("Stopping migration due to failure: %s", key)
                break
        return results

    def close(self):
        """Close database connection."""
        if self._connector:
            self._connector.disconnect()
            self._connector = None

    def __enter__(self) -> Self:
        """Use the manager as a context manager that closes its connection."""
        return self

    def __exit__(self, *_: object) -> None:
        """Close the database connection."""
        self.close()


def run_migrations(
    migration_dir: str, database_url: str, direction: str = "up"
) -> dict[str, Any]:
    """Run database migrations. direction is 'up' or 'down'."""
    manager = MigrationManager(workspace_dir=migration_dir, database_url=database_url)
    try:
        manager.load_migrations_from_directory()
        if direction == "up":
            results = manager.apply_pending_migrations()
            successful = sum(1 for r in results if r.success)
            return {
                "direction": "up",
                "migrations_processed": len(results),
                "successful": successful,
                "failed": len(results) - successful,
                "success": len(results) == successful,
                "results": [
                    {
                        "migration_id": r.migration_id,
                        "success": r.success,
                        "execution_time": r.execution_time,
                        "error_message": r.error_message,
                    }
                    for r in results
                ],
            }
        if direction == "down":
            result = manager._rollback()
            if result is None:
                return {
                    "direction": "down",
                    "migrations_processed": 0,
                    "success": True,
                    "message": "No migrations to rollback",
                }
            return {
                "direction": "down",
                "migrations_processed": 1,
                "success": result.success,
                "result": {
                    "migration_id": result.migration_id,
                    "success": result.success,
                    "execution_time": result.execution_time,
                    "error_message": result.error_message,
                },
            }
        raise CodomyrmexError(f"Invalid migration direction: {direction}")
    finally:
        manager.close()
