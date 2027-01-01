"""Local OpenStack account, Keystone identity and Designate DNS fixtures.

These service proxies operate on resources created by the test. User, project,
zone and address scope are enforced locally. Provider-side authentication,
replication and asynchronous transitions are outside the unit-test boundary.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from .cloud_compute import FakeBlockStorage, FakeCompute, FakeImage
from .cloud_network import FakeLoadBalancer, FakeNetwork
from .cloud_orchestration import FakeOrchestration
from .cloud_records import FakeService
from .cloud_storage import FakeSwift


class FakeOpenStack:
    """Expose the explicit service interfaces used by the real clients."""

    def __init__(self):
        self.closed = False
        self.identity = FakeIdentity(self)
        self.current_user_id = self.identity.add(
            "user", name="Owner", domain_id="local", is_enabled=True
        ).id
        self.current_project_id = self.identity.add(
            "project",
            name="Default",
            domain_id="local",
            description="Local project",
            is_enabled=True,
        ).id
        self.dns = FakeDNS(self)
        self.network = FakeNetwork(self)
        self.load_balancer = FakeLoadBalancer(self)
        self.compute = FakeCompute(self)
        self.image = FakeImage(self)
        self.block_storage = FakeBlockStorage(self)
        self.orchestration = FakeOrchestration(self)
        self.object_store = FakeSwift(self)

    def close(self):
        self.closed = True


class FakeIdentity(FakeService):
    """Scope credentials and role assignments to the requested user/project."""

    def get_user(self, key):
        return self.lookup("user", key)

    def projects(self):
        return self.select("project")

    def get_project(self, key):
        return self.lookup("project", key)

    def application_credentials(self, *, user):
        return self.select("application", user=user)

    def create_application_credential(self, *, user, name, roles, **options):
        if self.select("application", user=user, name=name):
            raise ValueError("Duplicate credential")
        item = self.add(
            "application",
            user=user,
            name=name,
            roles=[{"name": role} for role in (roles or [])],
            **options,
        )
        return SimpleNamespace(**vars(item), secret=f"local-{item.id}")

    def get_application_credential(self, *, user, application_credential):
        item = self.lookup("application", application_credential)
        return item if item and item.user == user else None

    def delete_application_credential(self, *, user, application_credential):
        if not self.get_application_credential(
            user=user, application_credential=application_credential
        ):
            raise KeyError(application_credential)
        self.remove("application", application_credential)

    def roles(self):
        return self.select("role")

    def get_role(self, key):
        return self.lookup("role", key)

    def role_assignments(self, *, user, project):
        return self.select("assignment", user=user, project=project)

    def credentials(self, *, user_id):
        return self.select("credential", user_id=user_id)

    def create_credential(self, *, user_id, project_id, type, blob):
        fields = json.loads(blob)
        item = self.add("credential", user_id=user_id, project_id=project_id, type=type)
        item.access = fields["access"] or f"access-{item.id}"
        item.secret = fields["secret"] or f"local-{item.id}"
        return item

    def delete_credential(self, key):
        self.remove("credential", key)


class FakeDNS(FakeService):
    """Persist zones, zone-scoped records and PTRs keyed by allocated IP."""

    def zones(self):
        return self.select("zone")

    def find_zone(self, key):
        return self.lookup("zone", key)

    def create_zone(self, *, name, email, ttl, description):
        if self.find_zone(name):
            raise ValueError("Duplicate zone")
        return self.add(
            "zone",
            name=name,
            email=email,
            ttl=ttl,
            description=description,
            type="PRIMARY",
            status="ACTIVE",
        )

    def update_zone(self, key, **fields):
        self.update("zone", key, **fields)

    def delete_zone(self, key):
        self.remove("zone", key)
        for item in self.recordsets(key):
            self.remove("record", item.id)

    def recordsets(self, zone):
        return self.select("record", zone=zone)

    def get_recordset(self, key, zone):
        record = self.lookup("record", key)
        return record if record and record.zone == zone else None

    def create_recordset(self, *, zone, name, type, **fields):
        if not self.find_zone(zone):
            raise KeyError(zone)
        if self.select("record", zone=zone, name=name, type=type):
            raise ValueError("Duplicate record")
        return self.add(
            "record", zone=zone, name=name, type=type, status="ACTIVE", **fields
        )

    def update_recordset(self, key, zone, **fields):
        if not self.get_recordset(key, zone):
            raise KeyError(key)
        self.update("record", key, **fields)

    def delete_recordset(self, key, zone):
        if not self.get_recordset(key, zone):
            raise KeyError(key)
        self.remove("record", key)

    def ptr_records(self):
        return self.select("ptr")

    def create_ptr_record(self, *, floating_ip_id, **fields):
        ip = self.account.network.find_ip(floating_ip_id)
        if not ip:
            raise KeyError(floating_ip_id)
        existing = self.get_ptr_record(ip.id)
        if existing:
            return self.update("ptr", existing.id, **fields)
        return self.add(
            "ptr",
            ip_id=ip.id,
            address=ip.floating_ip_address,
            status="ACTIVE",
            **fields,
        )

    def get_ptr_record(self, key):
        return next(iter(self.select("ptr", ip_id=key)), None)

    def delete_ptr_record(self, key):
        record = self.get_ptr_record(key)
        if not record:
            raise KeyError(key)
        self.remove("ptr", record.id)
