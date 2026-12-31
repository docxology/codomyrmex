"""Neutron and Octavia state used by the real network, DNS and metering clients.

Track relationships, query filters and cascading deletion. Addresses are
allocated locally from documentation ranges. No packets leave the test.
"""

from __future__ import annotations

from itertools import count

from .cloud_records import FakeService


class FakeNetwork(FakeService):
    def __init__(self, account):
        super().__init__(account)
        self.addresses = count(1)

    def networks(self):
        return self.select("network")

    def find_network(self, key):
        return self.lookup("network", key)

    def create_network(
        self, *, name, is_shared=False, is_router_external=False, **fields
    ):
        return self.add(
            "network",
            name=name,
            status="ACTIVE",
            is_shared=is_shared,
            is_router_external=is_router_external,
            subnet_ids=[],
            **fields,
        )

    def delete_network(self, key):
        network = self.find_network(key)
        if not network or network.subnet_ids:
            raise ValueError("Network missing or in use")
        self.remove("network", key)

    def create_subnet(self, *, network_id, **fields):
        network = self.find_network(network_id)
        if not network:
            raise KeyError(network_id)
        item = self.add("subnet", network_id=network_id, **fields)
        network.subnet_ids.append(item.id)
        return item

    def subnets(self):
        return self.select("subnet")

    def get_subnet(self, key):
        return self.lookup("subnet", key)

    def delete_subnet(self, key):
        subnet = self.remove("subnet", key)
        self.find_network(subnet.network_id).subnet_ids.remove(key)

    def routers(self):
        return self.select("router")

    def create_router(self, *, name, external_gateway_info=None, **fields):
        return self.add(
            "router",
            name=name,
            status="ACTIVE",
            interfaces=set(),
            external_gateway_info=external_gateway_info,
            **fields,
        )

    def add_interface_to_router(self, key, *, subnet_id):
        if not self.get_subnet(subnet_id):
            raise KeyError(subnet_id)
        self._table("router")[key].interfaces.add(subnet_id)

    def remove_interface_from_router(self, key, *, subnet_id):
        self._table("router")[key].interfaces.remove(subnet_id)

    def delete_router(self, key):
        if self._table("router")[key].interfaces:
            raise ValueError("Router in use")
        self.remove("router", key)

    def security_groups(self):
        return self.select("group")

    def create_security_group(self, *, name, description):
        return self.add(
            "group", name=name, description=description, security_group_rules=[]
        )

    def create_security_group_rule(self, *, security_group_id, **fields):
        group = self._table("group")[security_group_id]
        rule = self.add("rule", security_group_id=security_group_id, **fields)
        group.security_group_rules.append(rule)
        return rule

    def delete_security_group(self, key):
        group = self.remove("group", key)
        for rule in group.security_group_rules:
            self.remove("rule", rule.id)

    def ips(self):
        return self.select("ip")

    def find_ip(self, key):
        return next(
            (ip for ip in self.ips() if key in (ip.id, ip.floating_ip_address)), None
        )

    def create_ip(self, *, floating_network_id):
        if not self.find_network(floating_network_id):
            raise KeyError(floating_network_id)
        return self.add(
            "ip",
            floating_network_id=floating_network_id,
            floating_ip_address=f"192.0.2.{next(self.addresses)}",
            fixed_ip_address=None,
            port_id=None,
            status="DOWN",
        )

    def update_ip(self, key, *, port_id):
        return self.update(
            "ip", key, port_id=port_id, status="ACTIVE" if port_id else "DOWN"
        )

    def delete_ip(self, key):
        self.remove("ip", key)

    def get_quota(self, project_id):
        return self.quota(project_id)


class FakeLoadBalancer(FakeService):
    def load_balancers(self):
        return self.select("lb")

    def create_load_balancer(self, *, vip_subnet_id, **fields):
        if not self.account.network.get_subnet(vip_subnet_id):
            raise KeyError(vip_subnet_id)
        return self.add(
            "lb",
            vip_subnet_id=vip_subnet_id,
            operating_status="ONLINE",
            provisioning_status="ACTIVE",
            **fields,
        )

    def delete_load_balancer(self, key, *, cascade):
        listeners = self.listeners(loadbalancer_id=key)
        pools = self.pools(loadbalancer_id=key)
        if not cascade and (listeners or pools):
            raise ValueError("Load balancer in use")
        for pool in pools:
            self.delete_pool(pool.id)
        for listener in listeners:
            self.delete_listener(listener.id)
        self.remove("lb", key)

    def listeners(self, **filters):
        return self.select("listener", **filters)

    def create_listener(self, *, loadbalancer_id, **fields):
        if not self.lookup("lb", loadbalancer_id):
            raise KeyError(loadbalancer_id)
        return self.add("listener", loadbalancer_id=loadbalancer_id, **fields)

    def delete_listener(self, key):
        self.remove("listener", key)

    def pools(self, **filters):
        return self.select("pool", **filters)

    def create_pool(self, *, listener_id, loadbalancer_id, **fields):
        if listener_id:
            loadbalancer_id = self._table("listener")[listener_id].loadbalancer_id
        if loadbalancer_id and not self.lookup("lb", loadbalancer_id):
            raise KeyError(loadbalancer_id)
        return self.add(
            "pool", listener_id=listener_id, loadbalancer_id=loadbalancer_id, **fields
        )

    def delete_pool(self, key):
        self.remove("pool", key)
        for member in self.members(key):
            self.delete_member(member.id, key)
        for monitor in self.health_monitors(pool_id=key):
            self.delete_health_monitor(monitor.id)

    def members(self, pool_id):
        return self.select("member", pool_id=pool_id)

    def create_member(self, pool_id, **fields):
        if not self.lookup("pool", pool_id):
            raise KeyError(pool_id)
        return self.add("member", pool_id=pool_id, operating_status="ONLINE", **fields)

    def delete_member(self, key, pool_id):
        if self._table("member")[key].pool_id != pool_id:
            raise KeyError(key)
        self.remove("member", key)

    def health_monitors(self, **filters):
        return self.select("monitor", **filters)

    def create_health_monitor(self, *, pool_id, **fields):
        if not self.lookup("pool", pool_id):
            raise KeyError(pool_id)
        return self.add("monitor", pool_id=pool_id, **fields)

    def delete_health_monitor(self, key):
        self.remove("monitor", key)
