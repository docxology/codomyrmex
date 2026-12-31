"""Metering aggregates over resources stored in independent service accounts."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from codomyrmex.cloud.infomaniak.base import InfomaniakOpenStackBase
from codomyrmex.cloud.infomaniak.metering.client import InfomaniakMeteringClient


@pytest.fixture
def client(account):
    return InfomaniakMeteringClient(account)


@pytest.fixture
def resources(account):
    flavor = account.compute.add("flavor", vcpus=2, ram=2048, disk=10)
    server = account.compute.add(
        "server",
        name="app",
        status="ACTIVE",
        created_at=None,
        flavor={"id": flavor.id},
    )
    volume = account.block_storage.create_volume(name="data", size=50)
    network = account.network.create_network(name="external")
    ip = account.network.create_ip(floating_network_id=network.id)
    return server, volume, ip


def test_metering_contract(client):
    assert isinstance(client, InfomaniakOpenStackBase)
    assert client._service_name == "metering"


@pytest.mark.parametrize("count", [0, 1, 3])
def test_get_compute_usage(client, account, count):
    for size in range(1, count + 1):
        flavor = account.compute.add(
            "flavor", vcpus=size, ram=size * 1024, disk=size * 10
        )
        account.compute.add("server", flavor={"id": flavor.id})
    total = sum(range(1, count + 1))
    assert client.get_compute_usage() == {
        "instance_count": count,
        "total_vcpus": total,
        "total_ram_mb": total * 1024,
        "total_ram_gb": total,
        "total_disk_gb": total * 10,
        "period_start": None,
        "period_end": None,
    }


@pytest.mark.parametrize("flavor", [None, {}, {"id": "removed"}])
def test_compute_usage_missing_flavor(client, account, flavor):
    account.compute.add("server", flavor=flavor)
    result = client.get_compute_usage()
    assert result["instance_count"] == 1
    assert (
        result["total_vcpus"] == result["total_ram_mb"] == result["total_disk_gb"] == 0
    )


def test_compute_period(client):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = datetime(2026, 2, 1, tzinfo=UTC)
    result = client.get_compute_usage(start=start, end=end)
    assert result["period_start"] == start.isoformat()
    assert result["period_end"] == end.isoformat()


def test_storage_usage(client, account, resources):
    server, volume, _ = resources
    account.block_storage.create_volume(name="free", size=10)
    account.compute.create_volume_attachment(
        server=server.id, volume_id=volume.id, device=None
    )
    assert client.get_storage_usage() == {
        "volume_count": 2,
        "total_size_gb": 60,
        "attached_count": 1,
        "unattached_count": 1,
    }


def test_storage_usage_empty(client):
    assert client.get_storage_usage() == {
        "volume_count": 0,
        "total_size_gb": 0,
        "attached_count": 0,
        "unattached_count": 0,
    }


@pytest.mark.parametrize("port", [None, "used"])
def test_network_usage(client, account, resources, port):
    _, _, ip = resources
    account.network.create_router(name="gateway")
    account.network.create_security_group(name="web", description="Application")
    account.network.create_ip(floating_network_id=ip.floating_network_id)
    account.network.update_ip(ip.id, port_id=port)
    assert client.get_network_usage() == {
        "network_count": 1,
        "router_count": 1,
        "security_group_count": 1,
        "floating_ip_count": 2,
        "floating_ips_in_use": int(bool(port)),
    }


@pytest.mark.parametrize("payloads", [[], [b""], [b"test", b"abc"]])
def test_object_storage_usage(client, account, payloads):
    swift = account.object_store
    swift.create_container("empty")
    swift.create_container("data")
    for i, value in enumerate(payloads):
        swift.upload_object(
            container="data", name=str(i), data=value, content_type=None
        )
    size = sum(len(value) for value in payloads)
    assert client.get_object_storage_usage() == {
        "container_count": 2,
        "object_count": len(payloads),
        "total_bytes": size,
        "total_size_gb": size / (1024**3),
    }


def test_all_usage(client, resources):
    result = client.get_all_usage()
    timestamp = datetime.fromisoformat(result.pop("timestamp"))
    assert timestamp.tzinfo is UTC
    assert result == {
        "compute": client.get_compute_usage(),
        "storage": client.get_storage_usage(),
        "network": client.get_network_usage(),
        "object_storage": client.get_object_storage_usage(),
    }
    assert result["compute"]["instance_count"] == 1
    assert result["network"]["floating_ip_count"] == 1


def test_resources_with_usage(client, resources):
    server, volume, ip = resources
    assert client.list_resources_with_usage() == [
        {
            "type": "compute.instance",
            "id": server.id,
            "name": "app",
            "status": "ACTIVE",
            "created": None,
        },
        {
            "type": "storage.volume",
            "id": volume.id,
            "name": "data",
            "size_gb": 50,
            "status": "available",
        },
        {
            "type": "network.floating_ip",
            "id": ip.id,
            "address": ip.floating_ip_address,
            "in_use": False,
            "status": "DOWN",
        },
    ]


@pytest.mark.parametrize(
    ("offline", "remaining"),
    [
        ("compute", ["storage.volume", "network.floating_ip"]),
        ("block_storage", ["compute.instance", "network.floating_ip"]),
        ("network", ["compute.instance", "storage.volume"]),
    ],
)
def test_partial_outage(client, account, resources, offline, remaining):
    getattr(account, offline).online = False
    assert [item["type"] for item in client.list_resources_with_usage()] == remaining


def test_compute_quotas(client, account):
    account.compute.quotas[account.current_project_id] = SimpleNamespace(
        instances=10,
        cores=40,
        ram=8192,
        key_pairs=15,
        server_groups=5,
    )
    assert client.get_compute_quotas() == {
        "instances": 10,
        "cores": 40,
        "ram_mb": 8192,
        "key_pairs": 15,
        "server_groups": 5,
    }


def test_network_quotas(client, account):
    account.network.quotas[account.current_project_id] = SimpleNamespace(
        networks=10,
        subnets=20,
        routers=5,
        floatingips=8,
        security_groups=15,
        security_group_rules=200,
    )
    assert client.get_network_quotas() == {
        "networks": 10,
        "subnets": 20,
        "routers": 5,
        "floating_ips": 8,
        "security_groups": 15,
        "security_group_rules": 200,
    }


def test_storage_quotas(client, account):
    account.block_storage.quotas[account.current_project_id] = SimpleNamespace(
        volumes=100,
        gigabytes=2000,
        snapshots=200,
        backups=5,
    )
    assert client.get_storage_quotas() == {
        "volumes": 100,
        "gigabytes": 2000,
        "snapshots": 200,
        "backups": 5,
    }


@pytest.mark.parametrize(
    "method",
    [
        "get_compute_usage",
        "get_storage_usage",
        "get_network_usage",
        "get_object_storage_usage",
        "get_compute_quotas",
        "get_network_quotas",
        "get_storage_quotas",
    ],
)
def test_connection_error(client, account, method):
    account.close()
    assert getattr(client, method)() == {}
