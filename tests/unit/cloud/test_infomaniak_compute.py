"""Nova instance, image, flavor, keypair and availability-zone behavior."""

import pytest

from codomyrmex.cloud.common import ComputeClient
from codomyrmex.cloud.infomaniak.base import InfomaniakOpenStackBase
from codomyrmex.cloud.infomaniak.compute.client import InfomaniakComputeClient


@pytest.fixture
def client(account):
    return InfomaniakComputeClient(account)


@pytest.fixture
def catalog(account):
    flavor = account.compute.add(
        "flavor", name="small", vcpus=2, ram=2048, disk=20, is_public=True
    )
    image = account.image.add(
        "image",
        name="Linux",
        status="active",
        min_disk=10,
        min_ram=512,
        size=2048,
        created_at=None,
    )
    network = account.network.create_network(name="private")
    return flavor, image, network


@pytest.fixture
def instance(client, catalog):
    return client.create_instance("web", "small", "Linux", "private")


def test_client_contract(client, account):
    assert isinstance(client, InfomaniakOpenStackBase)
    assert isinstance(client, ComputeClient)
    assert client._service_name == "compute"
    with client as active:
        assert active is client
        assert not account.closed
    assert account.closed


def test_create_instance(client, catalog, account):
    flavor, image, network = catalog
    result = client.create_instance(
        "web",
        flavor.name,
        image.name,
        network.name,
        key_name="owner",
        security_groups=["default", "web"],
        user_data="bootstrap",
        availability_zone="zone-a",
    )
    assert result == {
        "id": result["id"],
        "name": "web",
        "status": "ACTIVE",
        "flavor": flavor.id,
        "image": image.id,
        "addresses": {network.name: []},
        "key_name": "owner",
        "created_at": None,
        "updated_at": None,
        "availability_zone": "zone-a",
        "security_groups": ["default", "web"],
    }
    assert account.compute.get_server(result["id"]).user_data == "bootstrap"


@pytest.mark.parametrize("missing", ["flavor", "image", "network"])
def test_create_instance_requires_existing_resources(client, catalog, missing):
    fields = {"flavor": "small", "image": "Linux", "network": "private"}
    fields[missing] = "missing"
    assert client.create_instance("invalid", **fields) is None
    assert client.list_instances() == []


def test_list_instances(client, instance):
    assert instance["name"] == "web"
    assert instance["security_groups"] == []
    assert client.list_instances() == [instance]


def test_get_instance(client, instance):
    assert client.get_instance(instance["id"]) == instance
    assert client.get_instance("unknown") is None


def test_server_missing_optional_fields(client, account, instance):
    key = instance["id"]
    account.compute.update(
        "server", key, flavor=None, image=None, addresses=None, security_groups=None
    )
    parsed = client.get_instance(key)
    assert parsed["flavor"] is None
    assert parsed["image"] is None
    assert parsed["addresses"] == {}
    assert parsed["security_groups"] == []


def test_start_and_stop_instance(client, instance):
    key = instance["id"]
    assert client.stop_instance(key)
    assert client.get_instance(key)["status"] == "SHUTOFF"
    assert client.start_instance(key)
    assert client.get_instance(key)["status"] == "ACTIVE"


@pytest.mark.parametrize("mode", ["SOFT", "HARD"])
def test_reboot_instance(client, instance, account, mode):
    key = instance["id"]
    assert client.reboot_instance(key, mode)
    assert account.compute.get_server(key).last_reboot == mode


def test_delete_instance(client, instance):
    assert client.delete_instance(instance["id"])
    assert client.list_instances() == []


def test_terminate_instance_forces_removal(client, instance, account):
    key = instance["id"]
    account.compute.update("server", key, status="ERROR")
    assert not client.delete_instance(key)
    assert client.terminate_instance(key)
    assert client.get_instance(key) is None


def test_list_images(client, catalog):
    _, image, _ = catalog
    assert client.list_images() == [vars(image)]


def test_get_image(client, catalog):
    _, image, _ = catalog
    expected = vars(image).copy()
    del expected["created_at"]
    assert client.get_image(image.id) == expected
    assert client.get_image("unknown") is None


def test_list_flavors(client, catalog):
    flavor, _, _ = catalog
    assert client.list_flavors() == [vars(flavor)]


@pytest.mark.parametrize("public", ["public-material", None])
def test_create_and_list_keypairs(client, public):
    pair = client.create_keypair("owner", public)
    assert pair["name"] == "owner"
    assert pair["fingerprint"]
    if public:
        assert pair["public_key"] == public
        assert "private_key" not in pair
    else:
        assert pair["public_key"] and pair["private_key"]
    assert client.list_keypairs() == [
        {
            "name": "owner",
            "fingerprint": pair["fingerprint"],
            "type": "ssh",
        }
    ]


def test_delete_keypair(client):
    assert client.create_keypair("owner")
    assert client.delete_keypair("owner")
    assert client.list_keypairs() == []


def test_list_availability_zones(client, account):
    account.compute.add("zone", name="dc3-a", state={"available": False})
    account.compute.add("zone", name="dc3-b")
    assert client.list_availability_zones() == [
        {"name": "dc3-a", "state": False},
        {"name": "dc3-b", "state": True},
    ]


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_instances", (), []),
        ("get_instance", ("server",), None),
        ("create_instance", ("app", "small", "Linux", "lan"), None),
        ("start_instance", ("server",), False),
        ("stop_instance", ("server",), False),
        ("reboot_instance", ("server",), False),
        ("delete_instance", ("server",), False),
        ("terminate_instance", ("server",), False),
        ("list_images", (), []),
        ("get_image", ("image",), None),
        ("list_flavors", (), []),
        ("list_keypairs", (), []),
        ("create_keypair", ("owner",), None),
        ("delete_keypair", ("owner",), False),
        ("list_availability_zones", (), []),
    ],
)
def test_connection_error(client, account, method, args, expected):
    account.close()
    assert getattr(client, method)(*args) == expected
