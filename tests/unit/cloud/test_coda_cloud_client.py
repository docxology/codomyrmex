"""Coda document lifecycle through a real requests session on loopback."""

import pytest
from tests._fakes.cloud_http import FakeCoda, serve

from codomyrmex.cloud.coda_io import CodaClient
from codomyrmex.cloud.common import CloudProvider, ResourceType


@pytest.fixture
def client():
    api = FakeCoda()
    with serve(api) as endpoint:
        coda = CodaClient(api_token=api.token, base_url=endpoint, timeout=5)
        coda.session.trust_env = False
        with coda.session:
            yield coda


class TestCodaCloudClient:
    def test_coda_list_resources(self, client):
        assert client.list_resources(ResourceType.DOCUMENT) == []
        doc = client.create_resource("Document 1", ResourceType.DOCUMENT, {})
        resources = client.list_resources(ResourceType.DOCUMENT)
        assert len(resources) == 1
        assert resources[0].id == doc.id
        assert resources[0].name == "Document 1"
        assert resources[0].provider == CloudProvider.CODA
        assert resources[0].resource_type == ResourceType.DOCUMENT
        assert resources[0].metadata["browser_link"] == f"/d/{doc.id}"

    def test_coda_get_resource(self, client):
        first = client.create_resource("First", ResourceType.DOCUMENT, {})
        second = client.create_resource("Second", ResourceType.DOCUMENT, {})
        assert first.id != second.id
        resource = client.get_resource(second.id)
        assert resource is not None
        assert resource.name == "Second"
        assert resource.metadata["browser_link"] == f"/d/{second.id}"

    def test_coda_create_resource(self, client):
        resource = client.create_resource("New Document", ResourceType.DOCUMENT, {})
        assert resource.id
        assert resource.name == "New Document"
        assert resource.provider == CloudProvider.CODA
        assert resource.created_at.year == 2023

    def test_coda_delete_resource(self, client):
        doc = client.create_resource("Retired", ResourceType.DOCUMENT, {})
        assert client.delete_resource(doc.id) is True
        assert client.get_resource(doc.id) is None
        assert client.list_resources(ResourceType.DOCUMENT) == []
        assert client.delete_resource(doc.id) is False
