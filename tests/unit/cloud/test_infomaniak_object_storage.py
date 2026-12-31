"""Swift and S3 data, metadata, file and bucket lifecycle contracts."""

from urllib.parse import parse_qs, urlsplit

import pytest

from codomyrmex.cloud.infomaniak.object_storage.client import (
    InfomaniakObjectStorageClient,
    InfomaniakS3Client,
)


@pytest.fixture
def swift(account):
    client = InfomaniakObjectStorageClient(account)
    assert client.create_container("data")
    return client


@pytest.fixture
def s3(bucket_store):
    client = InfomaniakS3Client(bucket_store)
    assert client.create_bucket("data")
    return client


def test_container_lifecycle(swift):
    assert swift.list_containers() == ["data"]
    assert swift.create_container("other")
    assert swift.list_containers() == ["data", "other"]
    assert swift.delete_container("data")
    assert swift.list_containers() == ["other"]


def test_swift_container_metadata(swift):
    assert swift.get_container_metadata("data") == {}
    assert swift.set_container_read_acl("data", ".r:*")
    assert swift.set_container_write_acl("data", "project:writers")
    assert swift.get_container_metadata("data") == {
        "read_acl": ".r:*",
        "write_acl": "project:writers",
    }
    assert swift.get_container_metadata("missing") == {}


@pytest.mark.parametrize("value", [b"", b"\x00binary\xff"])
def test_swift_roundtrip(swift, value):
    assert swift.upload_object(
        "data", "a", value, content_type="application/octet-stream"
    )
    assert swift.download_object("data", "a") == value
    metadata = swift.get_object_metadata("data", "a")
    assert metadata["name"] == "a"
    assert metadata["content_length"] == len(value)
    assert metadata["content_type"] == "application/octet-stream"
    assert metadata["etag"]
    assert metadata["last_modified"] is None
    assert swift.delete_object("data", "a")
    assert swift.download_object("data", "a") is None


@pytest.mark.parametrize("prefix", [None, "logs/", "empty/"])
def test_swift_prefix(swift, prefix):
    keys = ["data.csv", "logs/a", "logs/b"]
    for name in reversed(keys):
        assert swift.upload_object("data", name, name.encode())
    assert swift.list_objects("data", prefix=prefix) == [
        k for k in keys if k.startswith(prefix or "")
    ]


def test_swift_file_roundtrip(swift, tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_bytes(b"\xff\x01\x00")
    assert swift.upload_file("data", "doc", str(source), content_type="application/pdf")
    assert swift.get_object_metadata("data", "doc")["content_type"] == "application/pdf"
    assert swift.download_file("data", "doc", str(target))
    assert target.read_bytes() == source.read_bytes()


def test_swift_missing_file(swift, tmp_path):
    path = tmp_path / "missing"
    assert not swift.upload_file("data", "absent", str(path))
    assert not swift.download_file("data", "absent", str(path))
    assert not path.exists()


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_containers", (), []),
        ("create_container", ("another",), False),
        ("delete_container", ("data",), False),
        ("get_container_metadata", ("data",), {}),
        ("list_objects", ("data",), []),
        ("upload_object", ("data", "key", b"data"), False),
        ("download_object", ("data", "key"), None),
        ("delete_object", ("data", "key"), False),
        ("get_object_metadata", ("data", "key"), {}),
        ("set_container_read_acl", ("data", "group"), False),
        ("set_container_write_acl", ("data", "group"), False),
    ],
)
def test_swift_error(swift, account, method, args, expected):
    account.close()
    assert getattr(swift, method)(*args) == expected


@pytest.mark.parametrize("region", [None, "eu-west-1"])
def test_s3_bucket_lifecycle(s3, bucket_store, region):
    assert s3.list_buckets() == ["data"]
    assert not s3.bucket_exists("other")
    assert s3.create_bucket("other", region=region)
    assert bucket_store.buckets["other"].region == region
    assert s3.bucket_exists("other")
    assert s3.delete_bucket("other")
    assert not s3.bucket_exists("other")


@pytest.mark.parametrize("content_type", [None, "text/plain"])
def test_s3_files(s3, bucket_store, tmp_path, content_type):
    source, target = tmp_path / "in", tmp_path / "out"
    source.write_bytes(b"abc\x00def")
    assert s3.upload_file("data", "file", str(source), content_type=content_type)
    assert (
        bucket_store.head_object(Bucket="data", Key="file")["ContentType"]
        == content_type
    )
    assert s3.download_file("data", "file", str(target))
    assert target.read_bytes() == source.read_bytes()


@pytest.mark.parametrize("content_type", [None, "application/json"])
@pytest.mark.parametrize("value", [b"", b'{"a":1}'])
def test_s3_data(s3, bucket_store, content_type, value):
    assert s3.upload_data("data", "key", value, content_type=content_type)
    assert (
        bucket_store.head_object(Bucket="data", Key="key")["ContentType"]
        == content_type
    )
    assert s3.download_data("data", "key") == value
    assert s3.delete_object("data", "key")
    assert s3.download_data("data", "key") is None


def test_s3_metadata(s3, bucket_store):
    bucket_store.put_object(
        Bucket="data", Key="img", Body=b"png", Metadata={"owner": "test"}
    )
    assert s3.get_object_metadata("data", "img") == {"owner": "test"}
    assert s3.get_object_metadata("data", "missing") == {}


def test_s3_copy(s3):
    assert s3.create_bucket("destination")
    assert s3.upload_data("data", "source", b"payload")
    assert s3.copy_object("data", "source", "destination", "copy")
    assert s3.delete_object("data", "source")
    assert s3.download_data("destination", "copy") == b"payload"


@pytest.mark.parametrize("prefix", [None, "folder/", "absent/"])
def test_s3_lists_across_pages(s3, prefix):
    keys = [f"folder/key-{n}" for n in range(5)] + ["other"]
    for key in keys:
        assert s3.upload_data("data", key, key.encode())
    selected = [k for k in keys if k.startswith(prefix or "")]
    assert s3.list_objects("data", prefix=prefix, max_keys=3) == selected[:3]
    assert s3.list_objects_paginated("data", prefix=prefix) == selected


@pytest.mark.parametrize("count", [0, 3, 1000, 1001])
def test_s3_batch_delete(s3, count):
    keys = [f"key-{n}" for n in range(count)]
    for key in keys:
        assert s3.upload_data("data", key, b"value")
    assert s3.delete_objects_batch("data", keys) == {"deleted": count, "errors": []}
    assert s3.list_objects("data") == []


def test_s3_batch_delete_reports_partial_failure(s3, bucket_store):
    keys = ["first", "protected", "last"]
    for key in keys:
        assert s3.upload_data("data", key, b"data")
    bucket_store.buckets["data"].protected.add("protected")
    result = s3.delete_objects_batch("data", keys)
    assert result == {
        "deleted": 2,
        "errors": [{"Key": "protected", "Code": "AccessDenied"}],
    }
    assert s3.list_objects("data") == ["protected"]


def test_s3_versioning(s3):
    assert s3.get_versioning("data") is None
    assert s3.enable_versioning("data")
    assert s3.get_versioning("data") == "Enabled"


def test_s3_policy(s3):
    policy = '{"Version":"2012-10-17","Statement":[]}'
    assert s3.get_bucket_policy("data") is None
    assert s3.put_bucket_policy("data", policy)
    assert s3.get_bucket_policy("data") == policy


@pytest.mark.parametrize("operation", ["get_object", "put_object", "unknown_operation"])
def test_s3_presigned_url(operation):
    """Use the SDK's local signer. No HTTP request is sent."""
    boto3 = pytest.importorskip("boto3")
    from botocore.config import Config

    sdk = boto3.client(
        "s3",
        aws_access_key_id="local",
        aws_secret_access_key="example",  # pragma: allowlist secret
        endpoint_url="http://127.0.0.1",
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    try:
        client = InfomaniakS3Client(sdk)
        url = client.generate_presigned_url(
            "data", "my file", expires_in=120, operation=operation
        )
        if operation == "unknown_operation":
            assert url == ""
        else:
            parsed = urlsplit(url)
            assert parsed.hostname == "127.0.0.1"
            assert parsed.path == "/data/my%20file"
            assert parse_qs(parsed.query)["X-Amz-Expires"] == ["120"]
    finally:
        sdk.close()


@pytest.mark.parametrize(
    ("method", "args", "expected"),
    [
        ("list_buckets", (), []),
        ("create_bucket", ("other",), False),
        ("delete_bucket", ("data",), False),
        ("bucket_exists", ("data",), False),
        ("list_objects", ("data",), []),
        ("upload_data", ("data", "key", b"data"), False),
        ("download_data", ("data", "key"), None),
        ("delete_object", ("data", "key"), False),
        ("get_object_metadata", ("data", "key"), {}),
        ("copy_object", ("data", "key", "other", "key"), False),
        ("list_objects_paginated", ("data",), []),
        ("enable_versioning", ("data",), False),
        ("get_versioning", ("data",), None),
        ("get_bucket_policy", ("data",), None),
        ("put_bucket_policy", ("data", "{}"), False),
    ],
)
def test_s3_error(s3, bucket_store, method, args, expected):
    bucket_store.close()
    assert getattr(s3, method)(*args) == expected


def test_s3_error_during_batch(s3, bucket_store):
    bucket_store.close()
    result = s3.delete_objects_batch("data", ["a"])
    assert result == {
        "deleted": 0,
        "errors": [{"Key": "batch", "Message": "Storage unavailable"}],
    }
