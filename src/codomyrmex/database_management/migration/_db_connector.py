"""Database connection helpers for migration management."""

import re
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from threading import Lock
from typing import Any

from codomyrmex.exceptions import CodomyrmexError
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)

try:
    import psycopg2

    POSTGRESQL_AVAILABLE = True
except ImportError:
    POSTGRESQL_AVAILABLE = False

try:
    import pymysql

    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False


class DatabaseConnector:
    """Handles database connections for migrations."""

    def __init__(self, database_url: str):
        """Initialize database connector from URL."""
        self.database_url = database_url
        self._connection = None
        self._db_type = self._parse_db_type(database_url)
        self._migration_lock = Lock()

    @property
    def database_type(self) -> str:
        """Return the normalized driver family."""
        return self._db_type

    @property
    def placeholder(self) -> str:
        """DB-API positional marker for values passed separately to execute."""
        return "?" if self._db_type == "sqlite" else "%s"

    def _parse_db_type(self, url: str) -> str:
        """Parse database type from URL."""
        if url.startswith("sqlite"):
            return "sqlite"
        if url.startswith(("postgresql", "postgres")):
            return "postgresql"
        if url.startswith("mysql"):
            return "mysql"
        raise CodomyrmexError(f"Unsupported database URL format: {url}")

    def _parse_connection_params(self) -> dict[str, Any]:
        """Parse connection parameters from URL."""
        url = self.database_url
        if self._db_type == "sqlite":
            match = re.match(r"sqlite:///(.+)", url)
            if match:
                return {"database": match.group(1)}
            raise CodomyrmexError(f"Invalid SQLite URL: {url}")
        pattern = r"(?:postgresql|postgres|mysql)://(?:([^:]+):([^@]+)@)?([^:\/]+)(?::(\d+))?/(.+)"
        match = re.match(pattern, url)
        if match:
            return {
                "user": match.group(1)
                or ("postgres" if self._db_type == "postgresql" else "root"),
                "password": match.group(2) or "",
                "host": match.group(3),
                "port": int(match.group(4))
                if match.group(4)
                else (5432 if self._db_type == "postgresql" else 3306),
                "database": match.group(5),
            }
        raise CodomyrmexError(f"Invalid database URL: {url}")

    def connect(self):
        """Establish database connection."""
        params = self._parse_connection_params()
        if self._db_type == "sqlite":
            self._connection = sqlite3.connect(params["database"])
            self._connection.execute("PRAGMA foreign_keys = ON")
            logger.info("Connected to SQLite database: %s", params["database"])
        elif self._db_type == "postgresql":
            if not POSTGRESQL_AVAILABLE:
                raise CodomyrmexError(
                    "PostgreSQL driver not available. Install with: uv pip install psycopg2-binary"
                )
            self._connection = psycopg2.connect(
                host=params["host"],
                port=params["port"],
                database=params["database"],
                user=params["user"],
                password=params["password"],
            )
            logger.info("Connected to PostgreSQL database: %s", params["database"])
        elif self._db_type == "mysql":
            if not MYSQL_AVAILABLE:
                raise CodomyrmexError(
                    "MySQL driver not available. Install with: uv pip install pymysql"
                )
            self._connection = pymysql.connect(
                host=params["host"],
                port=params["port"],
                database=params["database"],
                user=params["user"],
                password=params["password"],
            )
            logger.info("Connected to MySQL database: %s", params["database"])

    def disconnect(self):
        """Close database connection."""
        if self._connection:
            self._connection.close()
            self._connection = None
            logger.info("Database connection closed")

    def execute(self, sql: str, params: tuple | None = None) -> tuple[int, Any]:
        """Execute SQL statement. Returns (rows_affected, cursor)."""
        if not self._connection:
            raise CodomyrmexError("Not connected to database")
        cursor = self._connection.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            return max(cursor.rowcount, 0), cursor
        except Exception as e:
            raise CodomyrmexError(f"SQL execution failed: {e}") from e

    @contextmanager
    def migration_transaction(self, *, write: bool) -> Generator[None, None, None]:
        """Own a fresh transaction through validation, migration SQL and tracking."""
        # The manager owns this connection. A previous read must never supply
        # the snapshot or the transaction start time for a following mutation.
        if not self._migration_lock.acquire(blocking=False):
            raise CodomyrmexError("Migration connection already in use")
        try:
            self.rollback()
            if self.database_type == "sqlite":
                if write:
                    # Without an explicit BEGIN Python can auto-commit leading DDL.
                    self.execute("BEGIN IMMEDIATE")
            elif self.database_type == "postgresql":
                self.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                self.execute("SET LOCAL TIME ZONE 'UTC'")
                self.execute("SET LOCAL row_security = off")
                if write:
                    self.execute("LOCK TABLE _migrations IN SHARE ROW EXCLUSIVE MODE")
            elif self.database_type == "mysql":
                self.execute("SET SESSION time_zone = '+00:00'")
                if write:
                    # A full locking read of the primary index also covers gaps
                    # in InnoDB at this isolation level, including an empty table.
                    self.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                    self.execute("START TRANSACTION")
                    self._require_innodb("_migrations")
            else:
                raise CodomyrmexError("Unsupported migration backend")
            yield
            self.commit()
        except BaseException:
            self.rollback()
            raise
        finally:
            self._migration_lock.release()

    def _require_innodb(self, table: str) -> None:
        """Pin table metadata for this transaction before inspecting the engine."""
        if not re.fullmatch(r"[A-Za-z_]\w*", table, re.ASCII):
            raise CodomyrmexError("Unsupported MySQL table identifier")
        self.execute(f"SELECT 1 FROM `{table}` LIMIT 0 FOR UPDATE")
        _, cursor = self.execute(
            "SELECT ENGINE FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
            (table,),
        )
        if list(cursor.fetchall()) != [("InnoDB",)]:
            raise CodomyrmexError(f"MySQL migration requires InnoDB table: {table}")

    def _migration_statements(self, sql: str) -> tuple[list[str], set[str]]:
        """Preflight the entire script before executing its first statement."""
        statements = self._split_sql_statements(sql)
        targets: set[str] = set()
        if not statements:
            raise CodomyrmexError("Unsupported empty migration script")
        for statement in statements:
            body = statement.removesuffix(";").strip()
            # psycopg2 accepts batches. Do not let a later statement commit
            # the transaction before the tracking write can be verified.
            if self.database_type != "sqlite" and ";" in body:
                raise CodomyrmexError("Unsupported embedded semicolon in migration")
            if self.database_type != "mysql":
                if not re.match(
                    r"(?:CREATE|ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|REPLACE|"
                    r"MERGE|SELECT|WITH)\b",
                    body,
                    re.IGNORECASE | re.ASCII,
                ):
                    raise CodomyrmexError("Unsupported migration statement")
                continue
            # MySQL DDL implicitly commits. Only admit simple single-target
            # data changes whose engine can be checked before execution.
            if re.fullmatch(r"SELECT\s+[0-9]+", body, re.IGNORECASE | re.ASCII):
                continue
            match = re.match(
                r"(?:(?:INSERT\s+INTO)\s+([a-z_]\w*)\s*(?=\(|VALUES\b)"
                r"|UPDATE\s+([a-z_]\w*)\s+SET\b"
                r"|DELETE\s+FROM\s+([a-z_]\w*)\s*(?=WHERE\b|$))",
                body,
                re.IGNORECASE | re.ASCII,
            )
            if not match or "/*" in body:
                raise CodomyrmexError(
                    "Unsupported MySQL migration. Use simple InnoDB data changes."
                )
            table = next(group for group in match.groups() if group is not None)
            if table.lower() == "_migrations":
                raise CodomyrmexError("Unsupported migration tracking table change")
            targets.add(table)
        return statements, targets

    def execute_migration_script(self, sql: str) -> tuple[int, int]:
        """Execute a preflighted script inside the manager's transaction."""
        statements, targets = self._migration_statements(sql)
        for table in sorted(targets):
            self._require_innodb(table)
        return self._execute_statements(statements)

    def execute_script(self, sql_script: str) -> tuple[int, int]:
        """Execute multiple SQL statements. Returns (total_rows_affected, statements_executed)."""
        if not self._connection:
            raise CodomyrmexError("Not connected to database")
        return self._execute_statements(self._split_sql_statements(sql_script))

    def _execute_statements(self, statements: list[str]) -> tuple[int, int]:
        total_rows = 0
        statements_executed = 0
        for statement in statements:
            statement = statement.strip()
            if statement and not statement.startswith("--"):
                rows, _ = self.execute(statement)
                total_rows += rows
                statements_executed += 1
        return total_rows, statements_executed

    def _split_sql_statements(self, sql_script: str) -> list[str]:
        """Split SQL script into individual statements."""
        statements = []
        current = []
        for line in sql_script.split("\n"):
            line = line.strip()
            if line.startswith("--"):
                continue
            current.append(line)
            if line.endswith(";"):
                statements.append("\n".join(current))
                current = []
        if current:
            statements.append("\n".join(current))
        return [s for s in statements if s.strip()]

    def commit(self):
        """Commit transaction."""
        if self._connection:
            self._connection.commit()

    def rollback(self):
        """Rollback transaction."""
        if self._connection:
            self._connection.rollback()

    @property
    def connection(self):
        """Get raw connection."""
        return self._connection
