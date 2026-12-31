"""In-memory Swift and S3 data stores for isolated client tests.

Preserve object bytes, names, metadata, prefix filtering, pagination and
per-bucket configuration. Signatures belong to the optional boto3 SDK tests.
No external HTTP service or persistent bucket is needed.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from .cloud_records import FakeService


class FakeSwift(FakeService):
    def containers(self):
        for item in self.select("container"):
            item.count = len(item.objects)
            item.bytes = sum(obj.content_length for obj in item.objects.values())
            yield item

    def create_container(self, name):
        if not self.lookup("container", name):
            self.add("container", name=name, metadata={}, objects={})

    def delete_container(self, name):
        item = self.get_container_metadata(name)
        if item.objects:
            raise ValueError("Container is not empty")
        self.remove("container", item.id)

    def get_container_metadata(self, name):
        item = self.lookup("container", name)
        if not item:
            raise KeyError(name)
        return item

    def set_container_metadata(self, container, **fields):
        self.get_container_metadata(container).metadata.update(fields)

    def objects(self, container, *, prefix):
        entries = self.get_container_metadata(container).objects
        return [entries[key] for key in sorted(entries) if key.startswith(prefix or "")]

    def upload_object(self, *, container, name, data, content_type):
        entries = self.get_container_metadata(container).objects
        entries[name] = SimpleNamespace(
            name=name,
            data=bytes(data),
            content_type=content_type,
            content_length=len(data),
            etag=sha256(data).hexdigest(),
            last_modified_at=None,
        )

    def get_object_metadata(self, name, *, container):
        return self.get_container_metadata(container).objects[name]

    def download_object(self, container, name):
        return self.get_object_metadata(name, container=container).data

    def delete_object(self, name, *, container):
        del self.get_container_metadata(container).objects[name]


@dataclass
class BucketState:
    region: str | None
    objects: dict[str, dict] = field(default_factory=dict)
    protected: set[str] = field(default_factory=set)
    versioning: dict[str, str] = field(default_factory=dict)
    policy: str | None = None


class FakeS3:
    """Implement boto3's argument names and response shapes over real bytes."""

    def __init__(self):
        self.closed = False
        self._buckets: dict[str, BucketState] = {}

    def close(self):
        self.closed = True

    @property
    def buckets(self):
        if self.closed:
            raise ConnectionError("Storage unavailable")
        return self._buckets

    def create_bucket(self, *, Bucket, CreateBucketConfiguration=None):
        region = (CreateBucketConfiguration or {}).get("LocationConstraint")
        self.buckets.setdefault(Bucket, BucketState(region))

    def list_buckets(self):
        return {"Buckets": [{"Name": name} for name in sorted(self.buckets)]}

    def head_bucket(self, *, Bucket):
        if Bucket not in self.buckets:
            raise KeyError(Bucket)

    def delete_bucket(self, *, Bucket):
        if self.buckets[Bucket].objects:
            raise ValueError("Bucket is not empty")
        del self.buckets[Bucket]

    def list_objects_v2(self, *, Bucket, MaxKeys=1000, Prefix=""):
        keys = [
            key
            for key in sorted(self.buckets[Bucket].objects)
            if key.startswith(Prefix)
        ]
        return {"Contents": [{"Key": key} for key in keys[:MaxKeys]]}

    def get_paginator(self, operation):
        if operation != "list_objects_v2":
            raise ValueError(operation)
        return self

    def paginate(self, *, Bucket, Prefix=""):
        keys = [
            key
            for key in sorted(self.buckets[Bucket].objects)
            if key.startswith(Prefix)
        ]
        for start in range(0, len(keys), 2):
            yield {"Contents": [{"Key": key} for key in keys[start : start + 2]]}

    def put_object(self, *, Bucket, Key, Body, ContentType=None, Metadata=None):
        self.buckets[Bucket].objects[Key] = {
            "Body": bytes(Body),
            "ContentType": ContentType,
            "Metadata": dict(Metadata or {}),
        }

    def get_object(self, *, Bucket, Key):
        item = self.buckets[Bucket].objects[Key]
        return {**item, "Body": BytesIO(item["Body"])}

    def head_object(self, *, Bucket, Key):
        return {
            k: v for k, v in self.buckets[Bucket].objects[Key].items() if k != "Body"
        }

    def upload_file(self, path, bucket, key, *, ExtraArgs):
        self.put_object(
            Bucket=bucket, Key=key, Body=Path(path).read_bytes(), **ExtraArgs
        )

    def download_file(self, bucket, key, path):
        body = self.get_object(Bucket=bucket, Key=key)["Body"]
        Path(path).write_bytes(body.read())

    def copy_object(self, *, Bucket, Key, CopySource):
        source = self.buckets[CopySource["Bucket"]].objects[CopySource["Key"]]
        self.buckets[Bucket].objects[Key] = deepcopy(source)

    def delete_object(self, *, Bucket, Key):
        bucket = self.buckets[Bucket]
        if Key in bucket.protected:
            raise PermissionError(Key)
        bucket.objects.pop(Key, None)

    def delete_objects(self, *, Bucket, Delete):
        if len(Delete["Objects"]) > 1000:
            raise ValueError("Too many keys")
        deleted, errors = [], []
        for item in Delete["Objects"]:
            try:
                self.delete_object(Bucket=Bucket, Key=item["Key"])
            except PermissionError:
                errors.append({**item, "Code": "AccessDenied"})
            else:
                if not Delete["Quiet"]:
                    deleted.append(item)
        return {"Deleted": deleted, "Errors": errors}

    def put_bucket_versioning(self, *, Bucket, VersioningConfiguration):
        self.buckets[Bucket].versioning = dict(VersioningConfiguration)

    def get_bucket_versioning(self, *, Bucket):
        return self.buckets[Bucket].versioning

    def put_bucket_policy(self, *, Bucket, Policy):
        self.buckets[Bucket].policy = Policy

    def get_bucket_policy(self, *, Bucket):
        policy = self.buckets[Bucket].policy
        if policy is None:
            raise KeyError("NoSuchBucketPolicy")
        return {"Policy": policy}
