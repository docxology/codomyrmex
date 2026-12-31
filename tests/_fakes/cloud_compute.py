"""Nova, Glance and Cinder resource state for client-level tests.

Servers advance from BUILD to ACTIVE on wait. Attachments link compute records
to block volumes. Backups and snapshots preserve the source size at creation.
Key material is represented by opaque identifiers, never usable credentials.
"""

from __future__ import annotations

from hashlib import sha256
from types import SimpleNamespace

from .cloud_records import FakeService


class FakeImage(FakeService):
    def images(self):
        return self.select("image")

    def find_image(self, key):
        return self.lookup("image", key)


class FakeCompute(FakeService):
    def servers(self, *, all_projects=False):
        return self.select("server")

    def get_server(self, key):
        return self.lookup("server", key)

    def create_server(
        self, *, flavor_id, image_id, networks, security_groups, **fields
    ):
        if not self.get_flavor(flavor_id) or not self.account.image.find_image(
            image_id
        ):
            raise KeyError("Unknown flavor or image")
        addresses = {}
        for entry in networks:
            network = self.account.network.find_network(entry["uuid"])
            if network is None:
                raise KeyError(entry["uuid"])
            addresses[network.name] = []
        return self.add(
            "server",
            status="BUILD",
            flavor={"id": flavor_id},
            image={"id": image_id},
            addresses=addresses,
            security_groups=[{"name": name} for name in security_groups],
            created_at=None,
            updated_at=None,
            **fields,
        )

    def wait_for_server(self, server):
        return self.update("server", server.id, status="ACTIVE")

    def start_server(self, key):
        self.update("server", key, status="ACTIVE")

    def stop_server(self, key):
        self.update("server", key, status="SHUTOFF")

    def reboot_server(self, key, reboot_type):
        if reboot_type not in {"SOFT", "HARD"}:
            raise ValueError(reboot_type)
        self.update("server", key, status="ACTIVE", last_reboot=reboot_type)

    def delete_server(self, key, *, force):
        if not force and self.get_server(key).status == "ERROR":
            raise ValueError("Force is required for a failed instance")
        self.remove("server", key)

    def flavors(self):
        return self.select("flavor")

    def find_flavor(self, key):
        return self.lookup("flavor", key)

    def get_flavor(self, key):
        return self.lookup("flavor", key)

    def keypairs(self):
        return self.select("keypair")

    def create_keypair(self, *, name, public_key):
        if self.lookup("keypair", name):
            raise ValueError("Duplicate keypair")
        key = self.add("keypair", name=name)
        key.public_key = public_key or f"local-public-{key.id}"
        key.fingerprint = sha256(key.public_key.encode()).hexdigest()
        if public_key:
            return key
        return SimpleNamespace(**vars(key), private_key=f"local-private-{key.id}")

    def delete_keypair(self, name):
        key = self.lookup("keypair", name)
        if not key:
            raise KeyError(name)
        self.remove("keypair", key.id)

    def availability_zones(self):
        return self.select("zone")

    def create_volume_attachment(self, *, server, volume_id, device):
        volume = self.account.block_storage.get_volume(volume_id)
        if not volume or not self.get_server(server):
            raise KeyError((server, volume_id))
        item = self.add("attachment", server=server, volume_id=volume_id, device=device)
        volume.attachments.append(
            {"attachment_id": item.id, "server_id": server, "device": device}
        )
        volume.status = "in-use"
        return item

    def volume_attachments(self, server):
        return self.select("attachment", server=server)

    def delete_volume_attachment(self, key, *, server):
        attachment = self.lookup("attachment", key)
        if not attachment or attachment.server != server:
            raise KeyError(key)
        self.remove("attachment", key)
        volume = self.account.block_storage.get_volume(attachment.volume_id)
        volume.attachments = [
            a for a in volume.attachments if a["attachment_id"] != key
        ]
        if not volume.attachments:
            volume.status = "available"

    def get_quota_set(self, project_id):
        return self.quota(project_id)


class FakeBlockStorage(FakeService):
    def volumes(self):
        return self.select("volume")

    def get_volume(self, key):
        return self.lookup("volume", key)

    def create_volume(
        self, *, name, size, volume_type=None, availability_zone=None, **fields
    ):
        if size <= 0:
            raise ValueError("Invalid volume size")
        return self.add(
            "volume",
            name=name,
            size=size,
            volume_type=volume_type,
            availability_zone=availability_zone,
            status="available",
            is_bootable=False,
            is_encrypted=False,
            attachments=[],
            created_at=None,
            **fields,
        )

    def delete_volume(self, key, *, force):
        volume = self.get_volume(key)
        if not volume:
            raise KeyError(key)
        if volume.status != "available" and not force:
            raise ValueError("Volume not available")
        self.remove("volume", key)

    def extend_volume(self, key, size):
        volume = self.get_volume(key)
        if not volume or size <= volume.size:
            raise ValueError("Expected larger volume")
        self.update("volume", key, size=size)

    def backups(self):
        return self.select("backup")

    def snapshots(self):
        return self.select("snapshot")

    def _save(self, kind, volume_id, force, **fields):
        volume = self.get_volume(volume_id)
        if not volume or (volume.attachments and not force):
            raise ValueError("Volume unavailable")
        return self.add(
            kind,
            volume_id=volume_id,
            size=volume.size,
            status="available",
            created_at=None,
            **fields,
        )

    def create_backup(self, *, volume_id, force, is_incremental, **fields):
        return self._save(
            "backup", volume_id, force, is_incremental=is_incremental, **fields
        )

    def create_snapshot(self, *, volume_id, force, **fields):
        return self._save("snapshot", volume_id, force, **fields)

    def restore_backup(self, key, *, volume_id, name):
        backup = self.lookup("backup", key)
        if not backup:
            raise KeyError(key)
        if volume_id:
            volume = self.update("volume", volume_id, size=backup.size)
        else:
            volume = self.create_volume(name=name or backup.name, size=backup.size)
        return SimpleNamespace(volume_id=volume.id)

    def _delete_copy(self, kind, key, force):
        item = self.lookup(kind, key)
        if not item:
            raise KeyError(key)
        if item.status != "available" and not force:
            raise ValueError("Resource unavailable")
        self.remove(kind, key)

    def delete_backup(self, key, *, force):
        self._delete_copy("backup", key, force)

    def delete_snapshot(self, key, *, force):
        self._delete_copy("snapshot", key, force)

    def get_quota_set(self, project_id):
        return self.quota(project_id)
