"""Designate lifecycle, normalization, resource isolation and offline behavior."""

import pytest

from codomyrmex.cloud.infomaniak.dns.client import InfomaniakDNSClient


@pytest.fixture
def client(account):
    return InfomaniakDNSClient(account)


@pytest.fixture
def zone(client):
    return client.create_zone("example.org", "admin@example.org")["id"]


@pytest.fixture
def record(client, zone):
    return client.create_record(zone, "www.example.org", "A", ["192.0.2.1"])["id"]


@pytest.fixture
def address(account):
    external = account.network.create_network(name="external")
    return account.network.create_ip(
        floating_network_id=external.id
    ).floating_ip_address


def test_list_zones(client, zone):
    assert client.list_zones() == [
        {
            "id": zone,
            "name": "example.org.",
            "email": "admin@example.org",
            "status": "ACTIVE",
            "type": "PRIMARY",
            "ttl": 3600,
        }
    ]


def test_get_zone(client, zone):
    assert client.get_zone(zone) == {
        "id": zone,
        "name": "example.org.",
        "email": "admin@example.org",
        "status": "ACTIVE",
        "ttl": 3600,
    }
    assert client.get_zone("missing") is None


@pytest.mark.parametrize("name", ["example.net", "example.net."])
def test_create_zone_normalizes_name(client, name):
    created = client.create_zone(name, "ops@example.net", ttl=7200)
    assert created["name"] == "example.net."
    assert client.get_zone(created["id"])["ttl"] == 7200
    assert client.create_zone(name, "ops@example.net") is None


def test_update_zone(client, zone, account):
    assert client.update_zone(zone, email="new@example.org", ttl=7200)
    assert client.update_zone(zone, description="Production")
    assert client.get_zone(zone)["email"] == "new@example.org"
    assert client.get_zone(zone)["ttl"] == 7200
    assert account.dns.find_zone(zone).description == "Production"


def test_delete_zone(client, zone):
    assert client.delete_zone(zone)
    assert client.get_zone(zone) is None
    assert client.list_zones() == []


def test_list_records(client, zone, record):
    assert client.list_records(zone) == [
        {
            "id": record,
            "name": "www.example.org.",
            "type": "A",
            "records": ["192.0.2.1"],
            "ttl": 3600,
            "status": "ACTIVE",
        }
    ]


def test_get_record_respects_zone(client, zone, record):
    other = client.create_zone("example.net", "admin@example.net")["id"]
    assert client.get_record(other, record) is None
    assert not client.update_record(other, record, ttl=10)
    assert not client.delete_record(other, record)
    assert client.get_record(zone, record)["ttl"] == 3600


@pytest.mark.parametrize("name", ["mail.example.org", "mail.example.org."])
def test_create_record_normalizes_name(client, zone, name):
    values = ["10 mx1.example.org."]
    created = client.create_record(zone, name, "MX", values, ttl=600)
    assert created["name"] == "mail.example.org."
    assert created["type"] == "MX"
    assert client.get_record(zone, created["id"]) == {
        "id": created["id"],
        "name": "mail.example.org.",
        "type": "MX",
        "records": values,
        "ttl": 600,
    }
    assert client.create_record(zone, name, "MX", values) is None


def test_update_record(client, zone, record, account):
    values = ["192.0.2.2"]
    assert client.update_record(zone, record, records=values, ttl=600)
    assert client.update_record(zone, record, description="Updated")
    assert client.get_record(zone, record)["records"] == values
    assert client.get_record(zone, record)["ttl"] == 600
    assert account.dns.get_recordset(record, zone).description == "Updated"


def test_delete_record(client, zone, record):
    assert client.delete_record(zone, record)
    assert client.get_record(zone, record) is None
    assert client.list_records(zone) == []
    assert not client.delete_record(zone, record)


@pytest.mark.parametrize("name", ["host.example.org", "host.example.org."])
def test_set_reverse_dns(client, address, name):
    ptr = client.set_reverse_dns(address, name, ttl=7200)
    assert ptr["ptrdname"] == "host.example.org."
    assert ptr["address"] == address
    assert client.get_reverse_dns(address) == {**ptr, "ttl": 7200}


def test_list_ptr_records(client, address):
    ptr = client.set_reverse_dns(address, "mail.example.org")
    assert client.list_ptr_records() == [{**ptr, "status": "ACTIVE"}]


def test_delete_reverse_dns(client, address):
    assert client.set_reverse_dns(address, "mail.example.org")
    assert client.delete_reverse_dns(address)
    assert client.get_reverse_dns(address) is None
    assert client.list_ptr_records() == []


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("set_reverse_dns", ("192.0.2.77", "missing.example.org"), None),
        ("get_reverse_dns", ("192.0.2.77",), None),
        ("delete_reverse_dns", ("192.0.2.77",), False),
    ],
)
def test_unknown_floating_ip(client, method, args, expected):
    assert getattr(client, method)(*args) is expected
    assert client.list_ptr_records() == []


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_zones", (), []),
        ("get_zone", ("z",), None),
        ("create_zone", ("example.org", "ops@example.org"), None),
        ("update_zone", ("z",), False),
        ("delete_zone", ("z",), False),
        ("list_records", ("z",), []),
        ("get_record", ("z", "r"), None),
        ("create_record", ("z", "host", "A", ["192.0.2.1"]), None),
        ("update_record", ("z", "r"), False),
        ("delete_record", ("z", "r"), False),
        ("list_ptr_records", (), []),
        ("set_reverse_dns", ("192.0.2.1", "host"), None),
        ("get_reverse_dns", ("192.0.2.1",), None),
        ("delete_reverse_dns", ("192.0.2.1",), False),
    ],
)
def test_connection_error(client, account, method, args, expected):
    account.close()
    assert getattr(client, method)(*args) == expected
