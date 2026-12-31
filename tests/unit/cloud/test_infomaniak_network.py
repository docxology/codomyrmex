"""Neutron and Octavia tests using resource state and real client transforms."""

import pytest

from codomyrmex.cloud.infomaniak.network.client import InfomaniakNetworkClient


@pytest.fixture
def client(account):
    return InfomaniakNetworkClient(account)


@pytest.fixture
def network(client):
    return client.create_network("private", description="Application network")


@pytest.fixture
def subnet(client, network):
    return client.create_subnet(
        network["id"], "app", "10.0.1.0/24", gateway_ip="10.0.1.1"
    )


@pytest.fixture
def floating(client):
    client.create_network("public", is_router_external=True)
    return client.allocate_floating_ip("public")


@pytest.fixture
def lb(client, subnet):
    return client.create_loadbalancer("gateway", subnet["id"], vip_address="10.0.1.10")


@pytest.fixture
def listener(client, lb):
    return client.create_listener(lb["id"], "https", "HTTPS", 443)


@pytest.fixture
def pool(client, listener):
    return client.create_pool("web", "HTTP", "ROUND_ROBIN", listener_id=listener["id"])


@pytest.mark.parametrize("shared", [True, False])
def test_create_and_list_networks(client, account, shared):
    network = client.create_network(
        "shared", description="A test network", is_shared=shared
    )
    assert client.list_networks() == [
        {
            **network,
            "status": "ACTIVE",
            "is_shared": shared,
            "is_external": False,
            "subnets": [],
        }
    ]
    assert account.network.find_network(network["id"]).description == "A test network"


def test_delete_network(client, network):
    assert client.delete_network(network["id"])
    assert client.list_networks() == []
    assert not client.delete_network(network["id"])


@pytest.mark.parametrize("dhcp", [True, False])
def test_create_subnet(client, account, network, dhcp):
    created = client.create_subnet(
        network["id"],
        "documents",
        "10.0.1.0/24",
        gateway_ip="10.0.1.1",
        enable_dhcp=dhcp,
        dns_nameservers=["192.0.2.1"],
    )
    assert created["name"] == "documents"
    assert created["cidr"] == "10.0.1.0/24"
    stored = account.network.get_subnet(created["id"])
    assert stored.is_dhcp_enabled is dhcp
    assert stored.dns_nameservers == ["192.0.2.1"]
    assert client.list_networks()[0]["subnets"] == [created["id"]]


def test_list_subnets(client, network, subnet):
    assert client.list_subnets() == [
        {
            **subnet,
            "network_id": network["id"],
            "gateway_ip": "10.0.1.1",
            "ip_version": 4,
            "is_dhcp_enabled": True,
        }
    ]


def test_get_subnet(client, network, subnet):
    assert client.get_subnet(subnet["id"]) == {
        **subnet,
        "network_id": network["id"],
        "gateway_ip": "10.0.1.1",
        "ip_version": 4,
    }
    assert client.get_subnet("missing") is None


def test_delete_subnet(client, network, subnet):
    assert not client.delete_network(network["id"])
    assert client.delete_subnet(subnet["id"])
    assert client.list_subnets() == []
    assert client.list_networks()[0]["subnets"] == []
    assert client.delete_network(network["id"])


@pytest.mark.parametrize("external", ["public", "missing", None])
def test_create_router(client, external):
    network = client.create_network("public", is_router_external=True)
    router = client.create_router("gateway", external_network=external)
    gateway = {"network_id": network["id"]} if external == "public" else None
    assert client.list_routers() == [
        {**router, "status": "ACTIVE", "external_gateway": gateway}
    ]


def test_add_router_interface(client, subnet, account):
    router = client.create_router("gateway")["id"]
    assert client.add_router_interface(router, subnet["id"])
    assert account.network.lookup("router", router).interfaces == {subnet["id"]}
    assert not client.delete_router(router)


def test_remove_router_interface(client, subnet):
    router = client.create_router("gateway")["id"]
    assert not client.remove_router_interface(router, subnet["id"])
    assert client.add_router_interface(router, subnet["id"])
    assert client.remove_router_interface(router, subnet["id"])
    assert client.delete_router(router)
    assert client.list_routers() == []


@pytest.mark.parametrize("description", ["Database access", None])
def test_create_security_group(client, description):
    group = client.create_security_group("database", description)
    assert client.list_security_groups() == [
        {**group, "description": description or "", "rules_count": 0}
    ]


@pytest.mark.parametrize("direction", ["ingress", "egress"])
def test_add_security_group_rule(client, account, direction):
    group = client.create_security_group("web")["id"]
    rule = client.add_security_group_rule(
        group,
        direction=direction,
        protocol="tcp",
        port_range_min=443,
        port_range_max=443,
        remote_ip_prefix="192.0.2.0/24",
    )
    assert rule["direction"] == direction
    assert rule["protocol"] == "tcp"
    stored = account.network.lookup("rule", rule["id"])
    assert stored.security_group_id == group
    assert stored.port_range_min == stored.port_range_max == 443
    assert stored.remote_ip_prefix == "192.0.2.0/24"
    assert stored.ether_type == "IPv4"
    assert client.list_security_groups()[0]["rules_count"] == 1


def test_delete_security_group(client):
    group = client.create_security_group("web")
    assert client.delete_security_group(group["id"])
    assert client.list_security_groups() == []


def test_list_floating_ips(client, floating):
    assert client.list_floating_ips() == [
        {
            **floating,
            "fixed_ip_address": None,
            "status": "DOWN",
            "port_id": None,
        }
    ]


def test_allocate_floating_ip(client, account, floating):
    ip = account.network.find_ip(floating["floating_ip_address"])
    assert ip.floating_network_id == account.network.find_network("public").id
    assert ip.id == floating["id"]
    assert client.allocate_floating_ip("missing") is None


def test_associate_floating_ip(client, floating):
    assert client.associate_floating_ip(floating["id"], "port")
    assert client.list_floating_ips()[0]["port_id"] == "port"


def test_disassociate_floating_ip(client, floating):
    assert client.associate_floating_ip(floating["id"], "port")
    assert client.disassociate_floating_ip(floating["id"])
    assert client.list_floating_ips()[0]["port_id"] is None


def test_release_floating_ip(client, floating):
    assert client.release_floating_ip(floating["id"])
    assert client.list_floating_ips() == []


def test_create_loadbalancer(client, account, lb, subnet):
    assert lb["vip_address"] == "10.0.1.10"
    assert account.load_balancer.lookup("lb", lb["id"]).vip_subnet_id == subnet["id"]
    assert client.list_loadbalancers() == [
        {
            **lb,
            "operating_status": "ONLINE",
            "provisioning_status": "ACTIVE",
        }
    ]


def test_loadbalancer_cascade(client, lb, pool):
    assert client.add_pool_member(pool["id"], "10.0.1.15", 80)
    assert client.create_health_monitor(pool["id"], "HTTP", 10, 3)
    assert not client.delete_loadbalancer(lb["id"])
    assert client.delete_loadbalancer(lb["id"], cascade=True)
    assert client.list_loadbalancers() == []
    assert client.list_listeners() == []
    assert client.list_pools() == []
    assert client.list_pool_members(pool["id"]) == []
    assert client.list_health_monitors() == []


def test_delete_loadbalancer(client, lb):
    assert client.delete_loadbalancer(lb["id"])
    assert client.list_loadbalancers() == []


def test_create_listener(client, lb, listener):
    assert listener["name"] == "https"
    assert listener["protocol"] == "HTTPS"
    expected = {**listener, "loadbalancer_id": lb["id"], "protocol_port": 443}
    assert client.list_listeners() == [expected]
    assert client.list_listeners(lb["id"]) == [expected]
    assert client.list_listeners("other") == []


def test_delete_listener(client, listener):
    assert client.delete_listener(listener["id"])
    assert client.list_listeners() == []


def test_create_pool(client, lb, pool):
    expected = {**pool, "lb_algorithm": "ROUND_ROBIN"}
    assert pool["protocol"] == "HTTP"
    assert pool["name"] == "web"
    assert client.list_pools() == [expected]
    assert client.list_pools(lb["id"]) == [expected]
    assert client.list_pools("other") == []


def test_delete_pool(client, pool):
    assert client.delete_pool(pool["id"])
    assert client.list_pools() == []


@pytest.mark.parametrize("weight", [1, 2])
def test_add_pool_member(client, pool, subnet, weight):
    member = client.add_pool_member(
        pool["id"],
        "10.0.1.12",
        8080,
        weight=weight,
        name="app",
        subnet_id=subnet["id"],
    )
    assert member["port"] == 8080
    assert member["address"] == "10.0.1.12"
    assert client.list_pool_members(pool["id"]) == [
        {
            "id": member["id"],
            "name": "app",
            "address": "10.0.1.12",
            "protocol_port": 8080,
            "weight": weight,
            "operating_status": "ONLINE",
        }
    ]
    assert client.list_pool_members("other") == []


def test_remove_pool_member(client, pool):
    member = client.add_pool_member(pool["id"], "10.0.1.12", 80)
    assert not client.remove_pool_member("other", member["id"])
    assert client.remove_pool_member(pool["id"], member["id"])
    assert client.list_pool_members(pool["id"]) == []


@pytest.mark.parametrize("retries", [1, 3])
def test_create_health_monitor(client, pool, retries):
    monitor = client.create_health_monitor(
        pool["id"],
        "HTTP",
        delay=10,
        timeout=5,
        max_retries=retries,
        name="app",
    )
    expected = {
        **monitor,
        "name": "app",
        "delay": 10,
        "timeout": 5,
        "max_retries": retries,
    }
    assert monitor["type"] == "HTTP"
    assert monitor["pool_id"] == pool["id"]
    assert client.list_health_monitors() == [expected]
    assert client.list_health_monitors(pool["id"]) == [expected]
    assert client.list_health_monitors("other") == []


def test_delete_health_monitor(client, pool):
    monitor = client.create_health_monitor(pool["id"], "HTTP", 10, 3)
    assert client.delete_health_monitor(monitor["id"])
    assert client.list_health_monitors() == []


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_networks", (), []),
        ("create_network", ("private",), None),
        ("delete_network", ("n",), False),
        ("list_subnets", (), []),
        ("create_subnet", ("n", "app", "10.0.0.0/24"), None),
        ("get_subnet", ("s",), None),
        ("delete_subnet", ("s",), False),
        ("list_routers", (), []),
        ("create_router", ("gateway",), None),
        ("add_router_interface", ("r", "s"), False),
        ("remove_router_interface", ("r", "s"), False),
        ("delete_router", ("r",), False),
        ("list_security_groups", (), []),
        ("create_security_group", ("group",), None),
        ("add_security_group_rule", ("group",), None),
        ("delete_security_group", ("group",), False),
        ("list_floating_ips", (), []),
        ("allocate_floating_ip", ("external",), None),
        ("associate_floating_ip", ("ip", "port"), False),
        ("disassociate_floating_ip", ("ip",), False),
        ("release_floating_ip", ("ip",), False),
        ("list_loadbalancers", (), []),
        ("create_loadbalancer", ("lb", "s"), None),
        ("delete_loadbalancer", ("lb",), False),
        ("list_listeners", (), []),
        ("create_listener", ("lb", "listener", "HTTP", 80), None),
        ("delete_listener", ("listener",), False),
        ("list_pools", (), []),
        ("create_pool", ("pool", "HTTP", "ROUND_ROBIN"), None),
        ("delete_pool", ("pool",), False),
        ("list_pool_members", ("pool",), []),
        ("add_pool_member", ("pool", "10.0.0.1", 80), None),
        ("remove_pool_member", ("pool", "member"), False),
        ("list_health_monitors", (), []),
        ("create_health_monitor", ("pool", "HTTP", 10, 3), None),
        ("delete_health_monitor", ("m",), False),
    ],
)
def test_connection_error(client, account, method, args, expected):
    account.close()
    assert getattr(client, method)(*args) == expected
