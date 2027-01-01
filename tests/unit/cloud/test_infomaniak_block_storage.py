"""Cinder volume operations with mutable attachments, backups and snapshots."""

from datetime import UTC, datetime

import pytest

from codomyrmex.cloud.infomaniak.block_storage.client import InfomaniakVolumeClient


@pytest.fixture
def client(account):
    return InfomaniakVolumeClient(account)


@pytest.fixture
def volume(client):
    return client.create_volume(
        50, "data", volume_type="ssd", availability_zone="dc3-a"
    )


@pytest.fixture
def server(account):
    return account.compute.add("server", name="app").id


def test_create_volume(client, account):
    result = client.create_volume(
        50,
        "data",
        description="Database",
        volume_type="ssd",
        availability_zone="dc3-a",
        snapshot_id="source",
        image_id="base",
    )
    assert result == {
        "id": result["id"],
        "name": "data",
        "status": "available",
        "size": 50,
        "volume_type": "ssd",
        "availability_zone": "dc3-a",
        "bootable": False,
        "encrypted": False,
        "attachments": [],
        "created_at": None,
    }
    stored = account.block_storage.get_volume(result["id"])
    assert (stored.description, stored.snapshot_id, stored.image_id) == (
        "Database",
        "source",
        "base",
    )


def test_list_volumes(client, volume):
    assert client.list_volumes() == [volume]


def test_get_volume(client, volume):
    assert client.get_volume(volume["id"]) == volume
    assert client.get_volume("missing") is None


@pytest.mark.parametrize("created", [None, datetime(2026, 1, 1, tzinfo=UTC)])
@pytest.mark.parametrize("attachments", [None, [{"server_id": "server"}]])
def test_volume_optional_fields(client, account, volume, created, attachments):
    key = volume["id"]
    account.block_storage.update(
        "volume", key, created_at=created, attachments=attachments
    )
    result = client.get_volume(key)
    assert result["created_at"] == (str(created) if created else None)
    assert result["attachments"] == (attachments or [])


def test_delete_volume_force(client, account, volume):
    key = volume["id"]
    account.block_storage.update("volume", key, status="error")
    assert not client.delete_volume(key)
    assert client.delete_volume(key, force=True)
    assert client.list_volumes() == []


def test_extend_volume(client, volume):
    key = volume["id"]
    assert client.extend_volume(key, 100)
    assert not client.extend_volume(key, 20)
    assert client.get_volume(key)["size"] == 100


def test_attach_volume(client, volume, server):
    key = volume["id"]
    assert client.attach_volume(key, server, device="/dev/vdb")
    attached = client.get_volume(key)
    assert attached["status"] == "in-use"
    assert len(attached["attachments"]) == 1
    assert attached["attachments"][0]["device"] == "/dev/vdb"
    assert attached["attachments"][0]["server_id"] == server


def test_detach_volume_selects_matching_attachment(client, volume, server):
    other = client.create_volume(10, "other")
    assert client.attach_volume(other["id"], server)
    assert client.attach_volume(volume["id"], server)
    assert client.detach_volume(volume["id"], server)
    assert client.get_volume(volume["id"])["attachments"] == []
    assert client.get_volume(other["id"])["status"] == "in-use"
    assert not client.detach_volume(volume["id"], server)


def test_create_and_list_backups(client, account, volume, server):
    key = volume["id"]
    assert client.attach_volume(key, server)
    assert client.create_backup(key, "regular") is None
    backup = client.create_backup(
        key, "manual", description="Before upgrade", incremental=True, force=True
    )
    assert backup == {
        "id": backup["id"],
        "name": "manual",
        "status": "available",
        "volume_id": key,
    }
    stored = account.block_storage.lookup("backup", backup["id"])
    assert stored.is_incremental and stored.description == "Before upgrade"
    assert client.list_backups() == [{**backup, "size": 50, "created_at": None}]


@pytest.mark.parametrize("existing", [True, False])
def test_restore_backup(client, volume, existing):
    backup = client.create_backup(volume["id"], "saved")
    assert client.extend_volume(volume["id"], 100)
    target = client.create_volume(10, "target")["id"] if existing else None
    restored = client.restore_backup(backup["id"], volume_id=target, name="restored")
    key = restored["volume_id"]
    assert key != volume["id"]
    if existing:
        assert key == target
    else:
        assert client.get_volume(key)["name"] == "restored"
    assert client.get_volume(key)["size"] == 50


def test_create_and_list_snapshots(client, account, volume, server):
    key = volume["id"]
    assert client.attach_volume(key, server)
    assert client.create_snapshot(key, "regular") is None
    snap = client.create_snapshot(
        key, "snapshot", description="Before resize", force=True
    )
    assert snap["volume_id"] == key
    assert snap["name"] == "snapshot"
    assert (
        account.block_storage.lookup("snapshot", snap["id"]).description
        == "Before resize"
    )
    assert client.list_snapshots() == [{**snap, "size": 50, "created_at": None}]


@pytest.mark.parametrize("kind", ["snapshot", "backup"])
@pytest.mark.parametrize("force", [True, False])
def test_delete_copy(client, account, volume, kind, force):
    item = getattr(client, f"create_{kind}")(volume["id"], "saved")
    delete = getattr(client, f"delete_{kind}")
    if force:
        account.block_storage.update(kind, item["id"], status="error")
        assert not delete(item["id"])
    assert delete(item["id"], force=force)
    assert getattr(client, f"list_{kind}s")() == []


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_volumes", (), []),
        ("get_volume", ("v",), None),
        ("create_volume", (10, "data"), None),
        ("delete_volume", ("v",), False),
        ("extend_volume", ("v", 20), False),
        ("attach_volume", ("v", "server"), False),
        ("detach_volume", ("v", "server"), False),
        ("list_backups", (), []),
        ("create_backup", ("v", "b"), None),
        ("restore_backup", ("b",), None),
        ("delete_backup", ("b",), False),
        ("list_snapshots", (), []),
        ("create_snapshot", ("v", "s"), None),
        ("delete_snapshot", ("s",), False),
    ],
)
def test_connection_error(client, account, method, args, expected):
    account.close()
    assert getattr(client, method)(*args) == expected
