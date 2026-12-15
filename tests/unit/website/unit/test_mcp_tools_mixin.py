"""Regression tests for the manifest catalogue and its HTTP failure boundary."""

import json
from contextlib import closing
from http.client import HTTPConnection
from http.server import HTTPServer
from threading import Thread
from typing import cast

import pytest

from codomyrmex.agents.pai.mcp_bridge import RESOURCE_DEFINITIONS
from codomyrmex.website.data_provider import DataProvider
from codomyrmex.website.server import WebsiteServer


@pytest.fixture(scope="module")
def catalogue(tmp_path_factory):
    return DataProvider(
        tmp_path_factory.mktemp("mcp-catalogue"), start_push=False
    ).get_mcp_tools()


@pytest.mark.unit
def test_catalogue_has_tools_resources_and_prompts(catalogue):
    assert isinstance(catalogue, dict)
    assert "error" not in catalogue
    for key in ("tools", "resources", "prompts"):
        assert isinstance(catalogue[key], list), key

    assert catalogue["tools"]
    required_fields = {"name", "description", "category", "is_destructive"}
    for tool in catalogue["tools"]:
        assert required_fields <= tool.keys(), tool
        assert isinstance(tool["is_destructive"], bool), tool


@pytest.mark.unit
def test_catalogue_uses_exact_manifest_names_for_trust(catalogue):
    tools = {tool["name"]: tool for tool in catalogue["tools"]}

    # Similar names do not inherit the trust classification of known tools.
    assert tools["codomyrmex.list_modules"]["is_destructive"] is False
    assert tools["codomyrmex.list_module_functions"]["is_destructive"] is True
    # Neither a read-looking name nor the lack of a mutating prefix is enough.
    assert tools["codomyrmex.analyze_python"]["is_destructive"] is True
    assert tools["codomyrmex.call_module_function"]["is_destructive"] is True
    assert tools["codomyrmex.deserialize_data"]["is_destructive"] is True
    assert tools["codomyrmex.deserialize_data"]["category"] == "serialization"
    assert tools["codomyrmex.deserialize_data"]["description"]
    assert any(
        resource["uri"] == "codomyrmex://modules" for resource in catalogue["resources"]
    )
    assert any(
        prompt["name"] == "codomyrmex.analyze_module" for prompt in catalogue["prompts"]
    )


@pytest.mark.unit
def test_catalogue_discovery_failure_is_sanitized_and_recoverable(tmp_path):
    provider = DataProvider(tmp_path, start_push=False)

    class CatalogueServer(WebsiteServer):
        root_dir = tmp_path
        data_provider = provider

    with HTTPServer(("127.0.0.1", 0), CatalogueServer) as server:

        def get_tools():
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=30)
            with closing(connection) as conn:
                conn.request("GET", "/api/tools")
                response = conn.getresponse()
                return response.status, json.load(response)

        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            status, initial = get_tools()
            assert status == 200
            assert initial["tools"]

            # Append only one entry to the real manifest metadata and remove it
            # regardless of either consumer's behavior.
            resource = cast("tuple[str, str, str, str]", ("invalid-resource",))
            RESOURCE_DEFINITIONS.append(resource)
            try:
                provider_unavailable = provider.get_mcp_tools()
                status, http_unavailable = get_tools()
            finally:
                RESOURCE_DEFINITIONS.remove(resource)

            assert isinstance(provider_unavailable, dict)
            error = provider_unavailable["error"]
            assert isinstance(error, str) and error.strip()
            assert provider_unavailable == {
                "tools": [],
                "resources": [],
                "prompts": [],
                "error": error,
            }
            assert "IndexError" not in error
            assert "tuple index out of range" not in error
            assert resource[0] not in error
            assert status == 503
            assert http_unavailable == provider_unavailable

            status, recovered = get_tools()
            assert status == 200
            assert "error" not in recovered
            assert recovered == initial
            assert provider.get_mcp_tools() == recovered
        finally:
            server.shutdown()
            thread.join()
