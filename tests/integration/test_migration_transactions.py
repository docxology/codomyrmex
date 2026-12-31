"""Driver regressions using only explicitly requested disposable local servers."""

import os

import pytest

from codomyrmex.database_management.migration.migration_manager import (
    DatabaseConnector,
    MigrationManager,
    run_migrations,
)
from codomyrmex.exceptions import CodomyrmexError

pytestmark = [
    pytest.mark.integration,
    pytest.mark.database,
    pytest.mark.skipif(
        os.environ.get("CODOMYRMEX_TEST_TEMP_DATABASES") != "1",
        reason="Requires opt-in temporary database servers and local binaries",
    ),
]


@pytest.fixture
def postgres_url():
    pytest.importorskip("psycopg2")
    temporary = pytest.importorskip("testing.postgresql")
    with temporary.Postgresql() as server:
        port = int(server.dsn()["port"])
        yield f"postgresql://127.0.0.1:{port}/test"


@pytest.fixture
def mysql_url():
    pytest.importorskip("pymysql")
    temporary = pytest.importorskip("testing.mysqld")
    with temporary.Mysqld(my_cnf={"bind-address": "127.0.0.1"}) as server:
        port = int(server.dsn()["port"])
        yield f"mysql://127.0.0.1:{port}/test"


def _rows(connector, sql):
    _, cursor = connector.execute(sql)
    return list(cursor.fetchall())


def test_postgres_status_read_cannot_backdate_a_later_apply(tmp_path, postgres_url):
    extensions = pytest.importorskip("psycopg2.extensions")
    workspace = str(tmp_path)
    with (
        MigrationManager(workspace, postgres_url) as reader,
        MigrationManager(workspace, postgres_url) as writer,
    ):
        later = writer.create_migration(
            "alpha", "", "CREATE TABLE later_item (id INT);", "DROP TABLE later_item;"
        )
        earlier = writer.create_migration(
            "zulu", "", "CREATE TABLE first_item (id INT);", "DROP TABLE first_item;"
        )
        reader.load_migrations_from_directory()
        connection = reader._get_connector()
        connection.execute("SET SESSION TIME ZONE 'Pacific/Honolulu'")
        connection.commit()
        assert reader.get_migration_status(later.id)["status"] == "pending"
        assert (
            connection.connection.get_transaction_status()
            == extensions.TRANSACTION_STATUS_IDLE
        )
        assert writer.apply_migration(earlier.id).success
        assert reader.apply_migration(later.id).success
        assert _rows(connection, "SELECT id FROM _migrations ORDER BY applied_at") == [
            (earlier.id,),
            (later.id,),
        ]

    result = run_migrations(workspace, postgres_url, direction="down")
    assert result["success"]
    assert result["result"]["migration_id"] == f"rollback_{later.id}"
    with MigrationManager(workspace, postgres_url) as fresh:
        connector = fresh._get_connector()
        assert _rows(connector, "SELECT id FROM _migrations") == [(earlier.id,)]
        assert _rows(
            connector,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema() "
            "AND table_name IN ('first_item', 'later_item')",
        ) == [("first_item",)]


def test_mysql_repeatable_read_cannot_hide_a_committed_child(tmp_path, mysql_url):
    workspace = str(tmp_path)
    setup = DatabaseConnector(mysql_url)
    setup.connect()
    try:
        # Exercise an existing tracking table with second-resolution timestamps.
        setup.execute(MigrationManager.MIGRATION_TABLE_SQL + " ENGINE=InnoDB")
        setup.execute("CREATE TABLE parent (id INT PRIMARY KEY) ENGINE=InnoDB")
        setup.execute("CREATE TABLE child (id INT PRIMARY KEY) ENGINE=InnoDB")
        setup.commit()
    finally:
        setup.disconnect()

    with (
        MigrationManager(workspace, mysql_url) as reader,
        MigrationManager(workspace, mysql_url) as writer,
    ):
        parent = writer.create_migration(
            "base", "", "INSERT INTO parent VALUES (1);", "DELETE FROM parent;"
        )
        child = writer.create_migration(
            "child",
            "",
            "INSERT INTO child VALUES (2);",
            "DELETE FROM child;",
            [parent.id],
        )
        assert writer.apply_migration(parent.id).success
        reader.load_migrations_from_directory()
        session = reader._get_connector()
        session.execute("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        session.commit()
        assert reader.get_migration_status(parent.id)["status"] == "applied"
        assert writer.apply_migration(child.id).success
        with pytest.raises(CodomyrmexError, match="depends on"):
            reader.rollback_migration(parent.id)
        assert reader.get_migration_status(child.id)["status"] == "applied"

    with MigrationManager(workspace, mysql_url) as fresh:
        connector = fresh._get_connector()
        assert _rows(connector, "SELECT id FROM parent") == [(1,)]
        assert _rows(connector, "SELECT id FROM child") == [(2,)]
        assert set(_rows(connector, "SELECT id, status FROM _migrations")) == {
            (parent.id, "applied"),
            (child.id, "applied"),
        }
        connector.execute("UPDATE _migrations SET applied_at = '2025-01-01 00:00:00'")
        connector.commit()

    result = run_migrations(workspace, mysql_url, direction="down")
    assert result["success"]
    assert result["result"]["migration_id"] == f"rollback_{child.id}"
    with MigrationManager(workspace, mysql_url) as fresh:
        connector = fresh._get_connector()
        assert _rows(connector, "SELECT id FROM parent") == [(1,)]
        assert not _rows(connector, "SELECT id FROM child")
        assert _rows(connector, "SELECT id FROM _migrations") == [(parent.id,)]


def test_mysql_refuses_implicit_commit_and_ambiguous_rollback(tmp_path, mysql_url):
    workspace = str(tmp_path)
    with MigrationManager(workspace, mysql_url) as manager:
        connector = manager._get_connector()
        connector.execute("CREATE TABLE item (id INT PRIMARY KEY) ENGINE=InnoDB")
        connector.commit()
        first = manager.create_migration(
            "first", "", "INSERT INTO item VALUES (1);", "DROP TABLE item;"
        )
        second = manager.create_migration(
            "second", "", "INSERT INTO item VALUES (2);", "DELETE FROM item WHERE id=2;"
        )
        assert manager.apply_migration(first.id).success
        assert manager.apply_migration(second.id).success
        result = manager.rollback_migration(first.id)
        assert not result.success
        assert result.error_message is not None
        assert "Unsupported MySQL" in result.error_message
        connector.execute("UPDATE _migrations SET applied_at = '2025-01-01 00:00:00'")
        connector.commit()

    with pytest.raises(CodomyrmexError, match="Ambiguous"):
        run_migrations(workspace, mysql_url, direction="down")
    with MigrationManager(workspace, mysql_url) as fresh:
        connector = fresh._get_connector()
        assert _rows(connector, "SELECT id FROM item ORDER BY id") == [(1,), (2,)]
        assert set(_rows(connector, "SELECT id FROM _migrations")) == {
            (first.id,),
            (second.id,),
        }


def test_postgres_suppressed_tracking_delete_restores_schema(tmp_path, postgres_url):
    workspace = str(tmp_path)
    with MigrationManager(workspace, postgres_url) as manager:
        item = manager.create_migration(
            "item", "", "CREATE TABLE item (id INT);", "DROP TABLE item;"
        )
        assert manager.apply_migration(item.id).success
        connector = manager._get_connector()
        connector.execute(
            "CREATE RULE block_delete AS ON DELETE TO _migrations DO INSTEAD NOTHING"
        )
        connector.commit()

    result = run_migrations(workspace, postgres_url, direction="down")
    assert not result["success"]
    assert result["result"]["error_message"]
    with MigrationManager(workspace, postgres_url) as fresh:
        connector = fresh._get_connector()
        assert _rows(connector, "SELECT count(*) FROM item") == [(0,)]
        assert _rows(connector, "SELECT id FROM _migrations") == [(item.id,)]
        connector.execute("DROP RULE block_delete ON _migrations")
        connector.commit()
    assert run_migrations(workspace, postgres_url, direction="down")["success"]


def test_mysql_failed_tracking_delete_restores_innodb_data(tmp_path, mysql_url):
    workspace = str(tmp_path)
    with MigrationManager(workspace, mysql_url) as manager:
        connector = manager._get_connector()
        connector.execute("CREATE TABLE item (id INT PRIMARY KEY) ENGINE=InnoDB")
        connector.commit()
        item = manager.create_migration(
            "item", "", "INSERT INTO item VALUES (1);", "DELETE FROM item WHERE id=1;"
        )
        assert manager.apply_migration(item.id).success
        connector.execute(
            "CREATE TRIGGER block_delete BEFORE DELETE ON _migrations "
            "FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'blocked'"
        )
        connector.commit()

    result = run_migrations(workspace, mysql_url, direction="down")
    assert not result["success"]
    assert "blocked" in result["result"]["error_message"]
    with MigrationManager(workspace, mysql_url) as fresh:
        connector = fresh._get_connector()
        assert _rows(connector, "SELECT id FROM item") == [(1,)]
        assert _rows(connector, "SELECT id FROM _migrations") == [(item.id,)]
        connector.execute("DROP TRIGGER block_delete")
        connector.commit()
    assert run_migrations(workspace, mysql_url, direction="down")["success"]


def test_mysql_refuses_nontransactional_target_before_any_write(tmp_path, mysql_url):
    with MigrationManager(str(tmp_path), mysql_url) as manager:
        connector = manager._get_connector()
        if not _rows(
            connector,
            "SELECT ENGINE FROM information_schema.ENGINES "
            "WHERE ENGINE='MyISAM' AND SUPPORT IN ('YES', 'DEFAULT')",
        ):
            pytest.skip("MyISAM unavailable for the negative control")
        connector.execute("CREATE TABLE item (id INT PRIMARY KEY) ENGINE=MyISAM")
        connector.commit()
        item = manager.create_migration("item", "", "INSERT INTO item VALUES (1);")
        result = manager.apply_migration(item.id)
        assert not result.success
        assert result.error_message is not None
        assert "InnoDB" in result.error_message
        assert not _rows(connector, "SELECT id FROM item")
        assert not _rows(connector, "SELECT id FROM _migrations")
