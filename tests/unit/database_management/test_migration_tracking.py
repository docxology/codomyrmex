"""Tracking records, rollback ordering and driver-specific value markers."""

import json
from datetime import datetime

import pytest

from codomyrmex.database_management.migration.migration_manager import (
    DatabaseConnector,
    MigrationManager,
    _latest_applied_id,
    run_migrations,
)
from codomyrmex.exceptions import CodomyrmexError


@pytest.mark.parametrize(
    ("url", "marker"),
    [
        ("sqlite:///:memory:", "?"),
        ("postgres://localhost/sample", "%s"),
        ("postgresql://localhost/sample", "%s"),
        ("mysql://localhost/sample", "%s"),
    ],
)
def test_driver_marker_does_not_require_a_connection(url, marker):
    assert DatabaseConnector(url).placeholder == marker


@pytest.mark.parametrize("names", [("alpha", "zulu"), ("zulu", "alpha")])
def test_down_after_reload_uses_insertion_order_for_sqlite_timestamp_ties(
    tmp_path, names
):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        first = manager.create_migration(
            names[0], "initial", "CREATE TABLE initial (id INT);", "DROP TABLE initial;"
        )
        last = manager.create_migration(
            names[1], "next", "CREATE TABLE added (id INT);", "DROP TABLE added;"
        )
        assert manager.apply_migration(first.id).success
        assert manager.apply_migration(last.id).success
        connector = manager._get_connector()
        connector.execute("UPDATE _migrations SET applied_at = '2025-01-01 00:00:00'")
        connector.commit()

    result = run_migrations(workspace, url, direction="down")
    assert result["success"]
    assert result["result"]["migration_id"] == f"rollback_{last.id}"
    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        remaining = manager.get_migration_status(first.id)
        assert remaining is not None
        assert remaining["status"] == "applied"
        assert datetime.fromisoformat(remaining["applied_at"]) == datetime(2025, 1, 1)
        assert [m.id for m in manager.get_pending_migrations()] == [last.id]
        _, cursor = manager._get_connector().execute(
            "SELECT name FROM sqlite_master WHERE name IN ('initial', 'added')"
        )
        assert cursor.fetchall() == [("initial",)]


@pytest.mark.parametrize(
    ("first_time", "second_time"),
    [
        ("2025-01-02 00:00:00", "2025-01-01 00:00:00"),
        # Both lexical order and insertion order put the earlier instant first.
        ("2025-01-02 00:00:00Z", "2025-01-02T01:00:00+02:00"),
    ],
)
def test_down_prefers_persisted_time_to_id_or_insertion_order(
    tmp_path, first_time, second_time
):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        first = manager.create_migration("alpha", "a", "SELECT 1;", "SELECT 1;")
        second = manager.create_migration("zulu", "z", "SELECT 2;", "SELECT 2;")
        assert manager.apply_migration(first.id).success
        assert manager.apply_migration(second.id).success
        connector = manager._get_connector()
        connector.execute(
            "UPDATE _migrations SET applied_at = CASE WHEN id = ? THEN ? ELSE ? END",
            (first.id, first_time, second_time),
        )
        connector.commit()
    result = run_migrations(workspace, url, direction="down")
    assert result["result"]["migration_id"] == f"rollback_{first.id}"


def test_rollback_protects_applied_dependents_after_reload(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        base = manager.create_migration("base", "base", "SELECT 1;", "SELECT 1;")
        child = manager.create_migration(
            "child", "depends", "SELECT 2;", "SELECT 2;", dependencies=[base.id]
        )
        assert manager.apply_migration(base.id).success
        assert manager.apply_migration(child.id).success
    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        with pytest.raises(CodomyrmexError, match="depends on"):
            manager.rollback_migration(base.id)
        assert all(m["status"] == "applied" for m in manager.list_migrations())
        assert manager.rollback_migration(child.id).success
        assert manager.rollback_migration(base.id).success


def _apply_pair(manager, *, dependent=True):
    # No foreign key protects the parent. Only the migration dependency does.
    base = manager.create_migration(
        "base", "base", "CREATE TABLE parent (id INT);", "DROP TABLE parent;"
    )
    dependencies = [base.id] if dependent else []
    child = manager.create_migration(
        "child",
        "depends",
        "CREATE TABLE child (id INT);",
        "DROP TABLE child;",
        dependencies=dependencies,
    )
    assert manager.apply_migration(base.id).success
    assert manager.apply_migration(child.id).success
    return base, child, dependencies


def _assert_pair_tables(connector):
    _, schema = connector.execute(
        "SELECT name FROM sqlite_master WHERE name IN ('parent', 'child')"
    )
    assert set(schema.fetchall()) == {("parent",), ("child",)}


def _assert_pair_applied(manager, base_id, child_id):
    connector = manager._get_connector()
    _assert_pair_tables(connector)
    _, tracking = connector.execute("SELECT id, status FROM _migrations")
    assert set(tracking.fetchall()) == {(base_id, "applied"), (child_id, "applied")}


@pytest.mark.parametrize(
    "first_time",
    [
        "unavailable",
        None,
        123,
        "2025-01-01",
        "2025-02-29 00:00:00",
        "2025-01-01T00:00:00+02:00",  # The other time has no offset.
    ],
)
def test_down_refuses_invalid_or_incomparable_times(tmp_path, first_time):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        first, second, _ = _apply_pair(manager, dependent=False)
        connector = manager._get_connector()
        connector.execute(
            "UPDATE _migrations SET applied_at = CASE WHEN id = ? THEN ? ELSE ? END",
            (first.id, first_time, "2025-03-01 00:00:00"),
        )
        connector.commit()

    with pytest.raises(CodomyrmexError, match="applied_at"):
        run_migrations(workspace, url, direction="down")
    with MigrationManager(workspace, url) as manager:
        _assert_pair_applied(manager, first.id, second.id)


def test_down_breaks_normalized_time_ties_by_sqlite_insertion_order(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        first, second, _ = _apply_pair(manager, dependent=False)
        connector = manager._get_connector()
        connector.execute(
            "UPDATE _migrations SET applied_at = CASE WHEN id = ? THEN ? ELSE ? END",
            (first.id, "2025-01-01T01:00:00+01:00", "2025-01-01 00:00:00.000Z"),
        )
        connector.commit()

    result = run_migrations(workspace, url, direction="down")
    assert result["success"]
    assert result["result"]["migration_id"] == f"rollback_{second.id}"


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "truncated",
        "missing_dependencies",
        "invalid_dependencies",
        "duplicate_dependencies",
    ],
)
def test_incomplete_definitions_prevent_destructive_rollback(tmp_path, damage):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        base, child, _ = _apply_pair(manager)
        definition = manager.migrations_dir / f"{child.id}.json"
        original = definition.read_bytes()
        if damage == "missing":
            definition.unlink()
        elif damage == "truncated":
            definition.write_bytes(original[:10])
        elif damage == "duplicate_dependencies":
            definition.write_bytes(original[:-1] + b', "dependencies": []}')
        else:
            data = json.loads(original)
            if damage == "missing_dependencies":
                del data["dependencies"]
            else:
                data["dependencies"] = {}
            definition.write_text(json.dumps(data))

        # The manager still has a complete copy in memory. Even the normally
        # eligible child must wait until the applied definitions are restored.
        with pytest.raises(CodomyrmexError, match=child.id):
            manager.rollback_migration(child.id)
        _assert_pair_applied(manager, base.id, child.id)

    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        with pytest.raises(CodomyrmexError, match=child.id):
            manager.rollback_migration(base.id)
        with pytest.raises(CodomyrmexError, match=child.id):
            run_migrations(workspace, url, direction="down")
        _assert_pair_applied(manager, base.id, child.id)

        definition.write_bytes(original)
        manager.load_migrations_from_directory()
        assert manager.rollback_migration(child.id).success
        assert manager.rollback_migration(base.id).success


def test_dependency_inputs_and_status_reports_are_detached(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        base, child, dependencies = _apply_pair(manager)
        dependencies.clear()
        assert child.dependencies == [base.id]

        status = manager.get_migration_status(child.id)
        assert status is not None
        status["dependencies"].clear()
        listed = next(m for m in manager.list_migrations() if m["id"] == child.id)
        assert listed["dependencies"] == [base.id]
        listed["dependencies"].clear()
        assert child.dependencies == [base.id]
        with pytest.raises(CodomyrmexError, match="depends on"):
            manager.rollback_migration(base.id)
        _assert_pair_applied(manager, base.id, child.id)
        assert manager.rollback_migration(child.id).success
        assert manager.rollback_migration(base.id).success
        assert child.status == base.status == "rolled_back"


@pytest.mark.parametrize("changed", ["memory", "dependencies", "sql", "rollback_sql"])
def test_conflicting_live_and_saved_definitions_block_rollback(tmp_path, changed):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        base, child, _ = _apply_pair(manager)
        definition = manager.migrations_dir / f"{child.id}.json"
        original = definition.read_bytes()
        if changed == "memory":
            child.dependencies.clear()
        else:
            data = json.loads(original)
            data[changed] = [] if changed == "dependencies" else "SELECT 1;"
            definition.write_text(json.dumps(data))

        with pytest.raises(CodomyrmexError, match=f"Definition changed.*{child.id}"):
            manager.rollback_migration(base.id)
        _assert_pair_applied(manager, base.id, child.id)
        definition.write_bytes(original)
        manager.load_migrations_from_directory()
        assert manager.rollback_migration(child.id).success
        assert manager.rollback_migration(base.id).success


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("dependencies", []),
        ("dependencies", ["missing_parent"]),
        ("sql", "CREATE TABLE other (id INT);"),
        ("rollback_sql", "DROP TABLE parent;"),
    ],
)
def test_rollback_checks_applied_definition_after_reload(tmp_path, field, replacement):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        base, child, _ = _apply_pair(manager)
        definition = manager.migrations_dir / f"{child.id}.json"
        original = definition.read_bytes()

    # Leave the file's old SQL checksum intact. Both reads will see the edit.
    data = json.loads(original)
    data[field] = replacement
    definition.write_text(json.dumps(data))
    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        with pytest.raises(CodomyrmexError, match=f"Definition changed.*{child.id}"):
            manager.rollback_migration(base.id)
        _assert_pair_applied(manager, base.id, child.id)
        with pytest.raises(CodomyrmexError, match=f"Definition changed.*{child.id}"):
            run_migrations(workspace, url, direction="down")
        _assert_pair_applied(manager, base.id, child.id)

        definition.write_bytes(original)
        manager.load_migrations_from_directory()
        assert manager.rollback_migration(child.id).success
        assert manager.rollback_migration(base.id).success


@pytest.mark.parametrize("checksum", ["sql_only", None, "v2:unknown"])
def test_unverifiable_tracking_record_is_not_rebuilt_from_disk(tmp_path, checksum):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        base, child, _ = _apply_pair(manager)
        if checksum == "sql_only":
            checksum = child.checksum
        connector = manager._get_connector()
        connector.execute(
            "UPDATE _migrations SET checksum = ? WHERE id = ?", (checksum, child.id)
        )
        connector.commit()

    assert run_migrations(workspace, url, direction="up")["migrations_processed"] == 0
    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        with pytest.raises(CodomyrmexError, match=f"Cannot verify.*{child.id}"):
            manager.rollback_migration(child.id)
        with pytest.raises(CodomyrmexError, match=f"Cannot verify.*{child.id}"):
            run_migrations(workspace, url, direction="down")
        _assert_pair_applied(manager, base.id, child.id)
        _, row = manager._get_connector().execute(
            "SELECT checksum FROM _migrations WHERE id = ?", (child.id,)
        )
        assert row.fetchone() == (checksum,)


def test_rollback_refuses_a_dependency_missing_from_tracking(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        base, child, _ = _apply_pair(manager)
        connector = manager._get_connector()
        connector.execute("DELETE FROM _migrations WHERE id = ?", (base.id,))
        connector.commit()
        manager.load_migrations_from_directory()
        with pytest.raises(CodomyrmexError, match=f"Unapplied dependencies.*{base.id}"):
            manager.rollback_migration(child.id)
        _assert_pair_tables(connector)
        _, rows = connector.execute("SELECT id FROM _migrations")
        assert rows.fetchall() == [(child.id,)]


def test_missing_dependencies_at_apply_cannot_be_verified_by_a_later_edit(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        base = manager.create_migration(
            "base", "", "CREATE TABLE parent (id INT);", "DROP TABLE parent;"
        )
        child = manager.create_migration(
            "child", "", "CREATE TABLE child (id INT);", "DROP TABLE child;"
        )
        definition = manager.migrations_dir / f"{child.id}.json"
        original = definition.read_bytes()
        data = json.loads(original)
        del data["dependencies"]
        definition.write_text(json.dumps(data))
        manager.load_migrations_from_directory()
        assert manager.apply_migration(base.id).success
        assert manager.apply_migration(child.id).success

    definition.write_bytes(original)
    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        with pytest.raises(CodomyrmexError, match=f"Cannot verify.*{child.id}"):
            manager.rollback_migration(base.id)
        _assert_pair_applied(manager, base.id, child.id)


def test_unapplied_legacy_definition_does_not_block_rollback(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        applied = manager.create_migration("applied", "", "SELECT 1;", "SELECT 2;")
        pending = manager.create_migration("pending", "", "SELECT 3;")
        assert manager.apply_migration(applied.id).success
        definition = manager.migrations_dir / f"{pending.id}.json"
        data = json.loads(definition.read_bytes())
        del data["dependencies"]
        definition.write_text(json.dumps(data))
        manager.load_migrations_from_directory()
        assert [m.id for m in manager.get_pending_migrations()] == [pending.id]
        assert manager.rollback_migration(applied.id).success


def test_coarse_timestamps_require_a_unique_dependency_order(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        parent = manager.create_migration("parent", "", "SELECT 1;")
        child = manager.create_migration(
            "child", "", "SELECT 2;", dependencies=[parent.id]
        )
        independent = manager.create_migration("other", "", "SELECT 3;")
        for migration in (parent, child):
            assert manager.apply_migration(migration.id).success
        connector = manager._get_connector()
        connector.execute("UPDATE _migrations SET applied_at = '2025-01-01 00:00:00'")
        connector.commit()
        # Use real tied database records, without relying on a rowid tie-break.
        applied = manager._read_tracking()
        assert (
            _latest_applied_id(
                applied, manager._verified_definitions(applied), use_rowid=False
            )
            == child.id
        )
        assert manager.apply_migration(independent.id).success
        connector.execute("UPDATE _migrations SET applied_at = '2025-01-01 00:00:00'")
        connector.commit()
        applied = manager._read_tracking()
        definitions = manager._verified_definitions(applied)
        with pytest.raises(CodomyrmexError, match="Ambiguous"):
            _latest_applied_id(applied, definitions, use_rowid=False)


def test_history_write_failure_does_not_reverse_a_committed_result(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        item = manager.create_migration(
            "item", "test", "CREATE TABLE committed (id INT);", "DROP TABLE committed;"
        )
        # A directory at the intended filename fails even as a privileged user.
        (manager.migration_history_dir / f"{item.id}_history.json").mkdir()
        result = manager.apply_migration(item.id)
        assert result.success
        assert item.status == "applied"
        assert manager.get_pending_migrations() == []
        assert manager.rollback_migration(item.id).success


def test_tracking_query_failure_does_not_mark_migration_pending(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        migration = manager.create_migration("item", "test", "SELECT 1;")
        assert manager.apply_migration(migration.id).success
        manager._get_connector().execute("DROP TABLE _migrations")
        with pytest.raises(CodomyrmexError, match="SQL execution failed"):
            manager.get_pending_migrations()


def _tracking_rows(connector):
    _, cursor = connector.execute("SELECT * FROM _migrations ORDER BY id")
    return cursor.fetchall()


@pytest.mark.parametrize("bad_status", [None, "", "applide", "APPLIED", "rolled_back"])
def test_unknown_status_never_hides_a_dependent_or_allows_retry(tmp_path, bad_status):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        base, child, _ = _apply_pair(manager)
        next_item = manager.create_migration("more", "", "CREATE TABLE more (id INT);")
        connector = manager._get_connector()
        connector.execute(
            "UPDATE _migrations SET status = ? WHERE id = ?", (bad_status, child.id)
        )
        connector.commit()
        before = _tracking_rows(connector)

    with MigrationManager(workspace, url) as manager:
        manager.load_migrations_from_directory()
        for operation in (
            lambda: manager.get_migration_status(child.id),
            manager.get_pending_migrations,
            lambda: manager.apply_migration(child.id),
            lambda: manager.apply_migration(next_item.id),
            lambda: manager.rollback_migration(base.id),
            lambda: run_migrations(workspace, url, direction="down"),
            lambda: run_migrations(workspace, url, direction="up"),
        ):
            with pytest.raises(CodomyrmexError, match=f"status.*{child.id}"):
                operation()

    with MigrationManager(workspace, url) as reader:
        connector = reader._get_connector()
        _assert_pair_tables(connector)
        assert _tracking_rows(connector) == before
        _, tables = connector.execute(
            "SELECT name FROM sqlite_master WHERE name='more'"
        )
        assert tables.fetchall() == []


def test_status_then_concurrent_apply_cannot_hide_committed_dependent(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with (
        MigrationManager(workspace, url) as writer,
        MigrationManager(workspace, url) as reader,
    ):
        parent = writer.create_migration(
            "base", "", "CREATE TABLE parent (id INT);", "DROP TABLE parent;"
        )
        child = writer.create_migration(
            "child",
            "",
            "CREATE TABLE child (id INT);",
            "DROP TABLE child;",
            [parent.id],
        )
        assert writer.apply_migration(parent.id).success
        reader.load_migrations_from_directory()
        assert reader.get_migration_status(parent.id)["status"] == "applied"
        assert writer.apply_migration(child.id).success
        with pytest.raises(CodomyrmexError, match="depends on"):
            reader.rollback_migration(parent.id)
        assert reader.get_migration_status(child.id)["status"] == "applied"

    with MigrationManager(workspace, url) as fresh:
        _assert_pair_applied(fresh, parent.id, child.id)


@pytest.mark.parametrize("action", ["RAISE(ABORT, 'blocked')", "RAISE(IGNORE)"])
@pytest.mark.parametrize("direction", ["up", "down"])
def test_failed_tracking_write_cannot_commit_sqlite_ddl(tmp_path, action, direction):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        item = manager.create_migration(
            "item", "", "CREATE TABLE item (id INT);", "DROP TABLE item;"
        )
        if direction == "down":
            assert manager.apply_migration(item.id).success
        connector = manager._get_connector()
        before = _tracking_rows(connector)
        event = "INSERT" if direction == "up" else "DELETE"
        connector.execute(
            f"CREATE TRIGGER block_tracking BEFORE {event} ON _migrations "
            f"BEGIN SELECT {action}; END"
        )
        connector.commit()

    result = run_migrations(workspace, url, direction=direction)
    assert not result["success"]
    failure = result["results"][0] if direction == "up" else result["result"]
    assert failure["error_message"]
    with MigrationManager(workspace, url) as fresh:
        connector = fresh._get_connector()
        assert _tracking_rows(connector) == before
        _, table = connector.execute("SELECT name FROM sqlite_master WHERE name='item'")
        assert table.fetchall() == ([("item",)] if direction == "down" else [])
        connector.execute("DROP TRIGGER block_tracking")
        connector.commit()
    assert run_migrations(workspace, url, direction=direction)["success"]


def test_trigger_cannot_silently_remove_another_applied_record(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        base, child, _ = _apply_pair(manager)
        connector = manager._get_connector()
        before = _tracking_rows(connector)
        connector.execute(
            "CREATE TRIGGER erase_more AFTER DELETE ON _migrations "
            "BEGIN DELETE FROM _migrations; END"
        )
        connector.commit()
        result = manager.rollback_migration(child.id)
        assert not result.success
        assert _tracking_rows(connector) == before
        _assert_pair_applied(manager, base.id, child.id)


@pytest.mark.parametrize(
    "changed", ["id", "dependencies", "sql", "rollback_sql", "file"]
)
def test_apply_only_tracks_the_verified_saved_definition(tmp_path, changed):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        item = manager.create_migration(
            "item", "", "CREATE TABLE item (id INT);", "DROP TABLE item;"
        )
        key = item.id
        if changed == "file":
            path = manager.migrations_dir / f"{key}.json"
            data = json.loads(path.read_bytes())
            del data["dependencies"]
            path.write_text(json.dumps(data))
        elif changed == "dependencies":
            item.dependencies.append("invented")
        else:
            setattr(item, changed, "SELECT 1;")
        with pytest.raises(CodomyrmexError, match=key):
            manager.apply_migration(key)
        connector = manager._get_connector()
        assert not _tracking_rows(connector)
        _, table = connector.execute("SELECT name FROM sqlite_master WHERE name='item'")
        assert table.fetchall() == []


@pytest.mark.parametrize("escape", ["COMMIT;", "END;", "ROLLBACK;", "SAVEPOINT a;"])
def test_migration_cannot_end_the_managers_transaction(tmp_path, escape):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        item = manager.create_migration(
            "item", "", "CREATE TABLE item (id INT);", f"DROP TABLE item;\n{escape}"
        )
        assert manager.apply_migration(item.id).success
        result = manager.rollback_migration(item.id)
        assert not result.success
        connector = manager._get_connector()
        assert len(_tracking_rows(connector)) == 1
        _, table = connector.execute("SELECT name FROM sqlite_master WHERE name='item'")
        assert table.fetchall() == [("item",)]


@pytest.mark.parametrize(
    ("backend", "script"),
    [
        ("postgresql", "DROP TABLE item; COMMIT;"),
        ("postgresql", "DROP TABLE item;\n/* control */ END;"),
        ("mysql", "DROP TABLE item;"),
        ("mysql", "INSERT INTO item VALUES (1);\nALTER TABLE item ADD x INT;"),
        ("mysql", "DELETE FROM other.item WHERE id = 1;"),
        ("mysql", "UPDATE item JOIN other SET other.id = 1;"),
        ("mysql", "DELETE FROM item; COMMIT;"),
        ("mysql", "/*!50000 DROP TABLE item */;"),
    ],
)
def test_unsupported_transaction_semantics_are_refused_offline(backend, script):
    connector = DatabaseConnector(f"{backend}://localhost/sample")
    with pytest.raises(CodomyrmexError, match="Unsupported"):
        connector._migration_statements(script)


def test_previous_read_snapshot_is_closed_before_mutation(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with (
        MigrationManager(workspace, url) as reader,
        MigrationManager(workspace, url) as writer,
    ):
        connection = reader._get_connector()
        _, journal = connection.execute("PRAGMA journal_mode=WAL")
        assert journal.fetchone() == ("wal",)
        parent = writer.create_migration(
            "base", "", "CREATE TABLE parent (id INT);", "DROP TABLE parent;"
        )
        child = writer.create_migration(
            "child",
            "",
            "CREATE TABLE child (id INT);",
            "DROP TABLE child;",
            [parent.id],
        )
        assert writer.apply_migration(parent.id).success
        reader.load_migrations_from_directory()
        connection.execute("BEGIN")
        assert len(_tracking_rows(connection)) == 1
        assert writer.apply_migration(child.id).success
        # This transaction demonstrably predates the writer's commit.
        assert len(_tracking_rows(connection)) == 1
        with pytest.raises(CodomyrmexError, match="depends on"):
            reader.rollback_migration(parent.id)
        assert not connection.connection.in_transaction
        _assert_pair_applied(reader, parent.id, child.id)


def test_busy_database_refuses_rollback_until_writer_releases_lock(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with (
        MigrationManager(workspace, url) as reader,
        MigrationManager(workspace, url) as writer,
    ):
        parent, child, _ = _apply_pair(reader)
        reader._get_connector().execute("PRAGMA busy_timeout = 0")
        writer._get_connector().execute("BEGIN IMMEDIATE")
        with pytest.raises(CodomyrmexError, match="locked"):
            reader.rollback_migration(child.id)
        _assert_pair_applied(reader, parent.id, child.id)
        writer._get_connector().rollback()
        assert reader.rollback_migration(child.id).success
        assert reader.rollback_migration(parent.id).success


def test_sql_callback_cannot_substitute_another_tracking_id(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        item = manager.create_migration(
            "item",
            "",
            "SELECT rename_item();\nCREATE TABLE item (id INT);",
            "DROP TABLE item;",
        )
        original_id = item.id

        def rename_item():
            item.id = "replacement"
            item.rollback_sql = "DROP TABLE unrelated;"
            return 1

        connector = manager._get_connector()
        connector.connection.create_function("rename_item", 0, rename_item)
        assert manager.apply_migration(original_id).success
        assert [row[0] for row in _tracking_rows(connector)] == [original_id]
        with pytest.raises(CodomyrmexError, match="Definition changed"):
            manager.rollback_migration(original_id)
        manager.load_migrations_from_directory()
        assert manager.rollback_migration(original_id).success


def test_backdated_insert_is_undone_before_it_can_reverse_down_order(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        first = manager.create_migration("first", "", "SELECT 1;", "SELECT 1;")
        second = manager.create_migration(
            "second", "", "CREATE TABLE second (id INT);", "DROP TABLE second;"
        )
        assert manager.apply_migration(first.id).success
        connector = manager._get_connector()
        before = _tracking_rows(connector)
        connector.execute(
            "CREATE TRIGGER backdate AFTER INSERT ON _migrations "
            "BEGIN UPDATE _migrations SET applied_at = '1900-01-01 00:00:00' "
            "WHERE id = NEW.id; END"
        )
        connector.commit()
        result = manager.apply_migration(second.id)
        assert not result.success
        assert result.error_message is not None
        assert "applied_at" in result.error_message
        assert _tracking_rows(connector) == before
        _, table = connector.execute(
            "SELECT name FROM sqlite_master WHERE name='second'"
        )
        assert table.fetchall() == []


def test_down_refuses_order_inconsistent_with_declared_dependencies(tmp_path):
    workspace = str(tmp_path)
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    with MigrationManager(workspace, url) as manager:
        parent, child, _ = _apply_pair(manager)
        connector = manager._get_connector()
        connector.execute(
            "UPDATE _migrations SET applied_at = CASE WHEN id = ? "
            "THEN '2025-01-02 00:00:00' ELSE '2025-01-01 00:00:00' END",
            (parent.id,),
        )
        connector.commit()

    with pytest.raises(CodomyrmexError, match="applied_at"):
        run_migrations(workspace, url, direction="down")
    with MigrationManager(workspace, url) as fresh:
        _assert_pair_applied(fresh, parent.id, child.id)


def test_batch_apply_cannot_be_redirected_by_a_mutable_definition_id(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        first = manager.create_migration(
            "alpha", "", "CREATE TABLE first_item (id INT);"
        )
        second = manager.create_migration(
            "zulu", "", "CREATE TABLE other_item (id INT);"
        )
        original = first.id
        first.id = second.id
        with pytest.raises(CodomyrmexError, match=original):
            manager.apply_pending_migrations()
        connector = manager._get_connector()
        assert not _tracking_rows(connector)
        _, tables = connector.execute(
            "SELECT name FROM sqlite_master WHERE name IN ('first_item', 'other_item')"
        )
        assert tables.fetchall() == []


def test_dry_run_checks_statement_safety_without_touching_schema(tmp_path):
    with MigrationManager(str(tmp_path), "sqlite:///:memory:") as manager:
        item = manager.create_migration(
            "item", "", "CREATE TABLE item (id INT);\nCOMMIT;"
        )
        with pytest.raises(CodomyrmexError, match="Unsupported"):
            manager.apply_migration(item.id, dry_run=True)
        connector = manager._get_connector()
        assert not _tracking_rows(connector)
        _, tables = connector.execute(
            "SELECT name FROM sqlite_master WHERE name='item'"
        )
        assert tables.fetchall() == []
