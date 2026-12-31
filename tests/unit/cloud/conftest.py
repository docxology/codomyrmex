"""Fresh in-memory cloud accounts and isolated credential inputs."""

import pytest
from tests._fakes.cloud_openstack import FakeOpenStack
from tests._fakes.cloud_storage import FakeS3


@pytest.fixture
def account():
    """Isolate resources and go offline at teardown."""
    connection = FakeOpenStack()
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def bucket_store():
    """Each test owns its S3 namespace."""
    return FakeS3()


@pytest.fixture
def infomaniak_openstack_env(monkeypatch):
    """Standard inputs for OpenStack credential parsing."""
    monkeypatch.setenv("INFOMANIAK_APP_CREDENTIAL_ID", "test-cred-id")
    monkeypatch.setenv("INFOMANIAK_APP_CREDENTIAL_SECRET", "test-cred-secret")
    monkeypatch.setenv(
        "INFOMANIAK_AUTH_URL", "https://api.pub1.infomaniak.cloud/identity/v3/"
    )
    monkeypatch.setenv("INFOMANIAK_REGION", "dc3-a")
    monkeypatch.delenv("INFOMANIAK_PROJECT_ID", raising=False)


@pytest.fixture
def infomaniak_s3_env(monkeypatch):
    """Standard inputs for S3 credential parsing."""
    monkeypatch.setenv("INFOMANIAK_S3_ACCESS_KEY", "test-s3-access")
    monkeypatch.setenv("INFOMANIAK_S3_SECRET_KEY", "test-s3-secret")
    monkeypatch.setenv("INFOMANIAK_S3_ENDPOINT", "https://s3.pub1.infomaniak.cloud/")
    monkeypatch.delenv("INFOMANIAK_S3_REGION", raising=False)
