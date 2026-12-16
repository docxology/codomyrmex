"""
Unit tests for the WebsiteServer class — Zero-Mock compliant.

Tests use a real TCPServer + DataProvider and make real HTTP requests.
Ollama-dependent tests use real Ollama calls and skip when unavailable.
"""

import http.client
import importlib.util
import json
import os
import socket
import socketserver
import threading
from functools import partial
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
import requests as _requests_lib

from codomyrmex.website.data_provider import DataProvider
from codomyrmex.website.server import WebsiteServer

_OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
_RUN_LIVE_OLLAMA = os.environ.get("RUN_LIVE_OLLAMA") == "1"


def _ollama_available() -> tuple[bool, str | None]:
    """Return (True, model_name) if Ollama server is reachable and has a model."""
    if not _RUN_LIVE_OLLAMA:
        return False, None
    try:
        resp = _requests_lib.get(f"{_OLLAMA_BASE_URL}/api/version", timeout=2)
        if resp.status_code != 200:
            return False, None
        # Find an available model
        tags_resp = _requests_lib.get(f"{_OLLAMA_BASE_URL}/api/tags", timeout=2)
        if tags_resp.status_code == 200:
            models = tags_resp.json().get("models", [])
            if models:
                models = sorted(models, key=lambda model: int(model.get("size", 0)))
                one_b = next(
                    (
                        model
                        for model in models
                        if "1b" in str(model.get("name", "")).lower()
                    ),
                    None,
                )
                selected = one_b or models[0]
                return True, selected["name"]
        return False, None
    except Exception:
        return False, None


_OLLAMA_AVAILABLE, _OLLAMA_MODEL = _ollama_available()
_skip_no_ollama = pytest.mark.skipif(
    not _OLLAMA_AVAILABLE, reason="Ollama server not reachable or no models installed"
)

_AGENTIC_MEMORY_AVAILABLE = (
    importlib.util.find_spec("codomyrmex.agentic_memory.mcp_tools") is not None
)
_skip_no_agentic_memory = pytest.mark.skipif(
    not _AGENTIC_MEMORY_AVAILABLE,
    reason="codomyrmex.agentic_memory.mcp_tools not installed",
)


# ── Helpers ─────────────────────────────────────────────────────────


def _build_project(tmp_path: Path) -> Path:
    """Create a minimal project tree that DataProvider can scan."""
    src = tmp_path / "src" / "codomyrmex"
    src.mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    # A module for get_modules
    mod = src / "fake_mod"
    mod.mkdir()
    (mod / "__init__.py").write_text('"""Fake module for testing."""\n')
    (mod / "AGENTS.md").write_text("Agent guide for fake_mod")
    # A config file
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "test"\n')
    # A README for docs
    (tmp_path / "README.md").write_text("# Test Project\n")
    return tmp_path


class _LiveServer:
    """Context-like helper wrapping a real TCPServer + WebsiteServer."""

    def __init__(self, root: Path, *, directory: Path | None = None):
        self.root = root
        self.provider = DataProvider(root)
        WebsiteServer.root_dir = root
        WebsiteServer.data_provider = self.provider
        # Allow port reuse across rapid test runs
        socketserver.TCPServer.allow_reuse_address = True
        handler = partial(WebsiteServer, directory=directory)
        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def shutdown(self):
        orchestrator = WebsiteServer._dispatch_orch
        stop = getattr(orchestrator, "stop", None)
        if callable(stop):
            stop()
        dispatch_thread = WebsiteServer._dispatch_thread
        if dispatch_thread is not None and dispatch_thread.is_alive():
            dispatch_thread.join(timeout=10)
        assert dispatch_thread is None or not dispatch_thread.is_alive(), (
            "Agent dispatch thread did not stop"
        )
        WebsiteServer._dispatch_orch = None
        WebsiteServer._dispatch_thread = None
        self.httpd.shutdown()
        self.httpd.server_close()
        self._thread.join(timeout=5)
        assert not self._thread.is_alive(), "HTTP server thread did not stop"

    # -- convenience request helpers --

    def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout: int = 10,
    ) -> tuple[int, http.client.HTTPMessage, bytes]:
        """Return the actual HTTP response without following redirects."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    def get(self, path: str) -> tuple[int, dict | list | str]:
        """Make a GET request and return (status, parsed_json)."""
        url = f"{self.base}{path}"
        try:
            # Initial MCP discovery can scan optional modules on a cold process.
            with urlopen(url, timeout=30) as resp:
                body = resp.read().decode()
                status = resp.status
            return status, json.loads(body)
        except HTTPError as e:
            # urlopen raised before any with-block could close the response.
            with e:
                body = e.read().decode()
            try:
                return e.code, json.loads(body)
            except json.JSONDecodeError:
                return e.code, body

    def post(
        self,
        path: str,
        payload: dict | None = None,
        origin: str | None = "http://127.0.0.1:8787",
        timeout: int = 30,
    ) -> tuple[int, dict]:
        """Make a POST request and return (status, parsed_json).

        Uses http.client for reliability with POST requests to avoid
        ConnectionResetError issues with urllib.request. The 30-second
        default matches GET requests and accommodates the first request in a
        worker, which may initialize Ollama configuration or discover MCP
        tools before sending its response.
        """
        body_bytes = json.dumps(payload or {}).encode()
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        status, response_headers, body = self.request(
            "POST", path, headers=headers, body=body_bytes, timeout=timeout
        )
        assert response_headers["Content-Length"] == str(len(body))
        try:
            return status, json.loads(body)
        except json.JSONDecodeError:
            return status, body.decode()  # type: ignore


@pytest.fixture
def local_upstream(monkeypatch):
    """Reserve a real loopback endpoint; listen only for the read-timeout tests."""
    with socket.socket() as upstream:
        upstream.bind(("127.0.0.1", 0))
        monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
        monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
        monkeypatch.setenv(
            "CODOMYRMEX_OLLAMA_URL", f"http://127.0.0.1:{upstream.getsockname()[1]}"
        )
        monkeypatch.setenv("CODOMYRMEX_OLLAMA_TIMEOUT", "0.25")
        yield upstream


@pytest.fixture
def live_server(tmp_path):
    """Yield a running _LiveServer with a real project tree."""
    root = _build_project(tmp_path)
    srv = _LiveServer(root)
    yield srv
    srv.shutdown()


@pytest.fixture
def generated_site(live_server):
    """Put a small linked website in the configured project's output."""
    site = live_server.root / "output" / "website"
    css = site / "assets" / "css"
    css.mkdir(parents=True)
    (css / "style.css").write_text("body { color: navy; }\n", encoding="utf-8")
    (site / "index.html").write_text(
        '<link rel="stylesheet" href="assets/css/style.css">'
        '<a href="tools.html">Tool catalog</a>\n',
        encoding="utf-8",
    )
    (site / "tools.html").write_text("<h1>Tool catalog</h1>\n", encoding="utf-8")
    return site


# ── Class-level Config Tests ────────────────────────────────────────


@pytest.mark.unit
class TestWebsiteServerInit:
    """Tests for WebsiteServer class attributes."""

    def test_has_class_level_config(self):
        """Test that class-level configuration attributes exist."""
        assert hasattr(WebsiteServer, "root_dir")
        assert hasattr(WebsiteServer, "data_provider")


# ── GET Endpoint Tests ──────────────────────────────────────────────


@pytest.mark.unit
class TestGETEndpoints:
    """Tests for all GET API endpoints via live HTTP requests."""

    def test_status_endpoint(self, live_server):
        """Test /api/status returns a dict with system information."""
        status, data = live_server.get("/api/status")
        assert status == 200
        assert isinstance(data, dict)
        assert "status" in data

    def test_health_endpoint(self, live_server):
        """Test /api/health returns comprehensive health data."""
        status, data = live_server.get("/api/health")
        assert status == 200
        assert isinstance(data, dict)

    def test_modules_list(self, live_server):
        """Test /api/modules returns module list containing fake_mod."""
        status, data = live_server.get("/api/modules")
        assert status == 200
        assert isinstance(data, list)
        names = [m["name"] for m in data]
        assert "fake_mod" in names

    def test_module_detail(self, live_server):
        """Test /api/modules/{name} returns module detail."""
        status, data = live_server.get("/api/modules/fake_mod")
        assert status == 200
        assert data["name"] == "fake_mod"

    def test_module_detail_404(self, live_server):
        """Test /api/modules/{name} returns 404 for unknown module."""
        status, data = live_server.get("/api/modules/nonexistent_xyz")
        assert status == 404
        assert "error" in data

    def test_agents_list(self, live_server):
        """Test /api/agents returns a list."""
        status, data = live_server.get("/api/agents")
        assert status == 200
        assert isinstance(data, list)

    def test_scripts_list(self, live_server):
        """Test /api/scripts returns a list."""
        status, data = live_server.get("/api/scripts")
        assert status == 200
        assert isinstance(data, list)

    def test_config_list(self, live_server):
        """Test /api/config returns config files including pyproject.toml."""
        status, data = live_server.get("/api/config")
        assert status == 200
        assert isinstance(data, list)
        names = [c["name"] for c in data]
        assert "pyproject.toml" in names

    def test_config_get(self, live_server):
        """Test /api/config/{name} returns file content."""
        status, data = live_server.get("/api/config/pyproject.toml")
        assert status == 200
        assert "content" in data
        assert "test" in data["content"]

    def test_config_get_traversal_blocked(self, live_server):
        """Test /api/config/../../etc/passwd returns 403."""
        status, _data = live_server.get("/api/config/../../etc/passwd")
        assert status in (403, 404)

    def test_docs_list(self, live_server):
        """Test /api/docs returns doc tree."""
        status, data = live_server.get("/api/docs")
        assert status == 200
        assert isinstance(data, dict)

    def test_docs_get(self, live_server):
        """Test /api/docs/{path} returns file content."""
        status, data = live_server.get("/api/docs/README.md")
        assert status == 200
        assert "content" in data
        assert "Test Project" in data["content"]

    def test_docs_get_404(self, live_server):
        """Test /api/docs/{path} returns 404 for missing file."""
        status, _data = live_server.get("/api/docs/NONEXISTENT_FILE_XYZ.md")
        assert status == 404

    def test_pipelines_list(self, live_server):
        """Test /api/pipelines returns a list."""
        status, data = live_server.get("/api/pipelines")
        assert status == 200
        assert isinstance(data, list)

    def test_awareness_endpoint(self, live_server):
        """Test /api/awareness returns PAI ecosystem data."""
        status, data = live_server.get("/api/awareness")
        assert status == 200
        assert isinstance(data, dict)
        assert "missions" in data
        assert "projects" in data
        assert "mermaid_graph" in data

    def test_llm_config_endpoint(self, live_server):
        """Test /api/llm/config returns LLM configuration."""
        status, data = live_server.get("/api/llm/config")
        assert status == 200
        assert isinstance(data, dict)
        assert "default_model" in data
        assert "preferred_models" in data
        assert "available_models" in data
        assert "ollama_host" in data

    def test_llm_config_returns_available_models(self, live_server):
        """Test that /api/llm/config includes available_models key."""
        status, data = live_server.get("/api/llm/config")
        assert status == 200
        assert isinstance(data["available_models"], list)

    def test_tools_endpoint(self, live_server):
        """Test /api/tools returns MCP tools, resources, and prompts."""
        status, data = live_server.get("/api/tools")
        assert status == 200
        assert isinstance(data, dict)
        assert "tools" in data
        assert "resources" in data
        assert "prompts" in data
        assert isinstance(data["tools"], list)

    def test_tools_have_expected_fields(self, live_server):
        """Test that each tool has name, description, category, is_destructive."""
        status, data = live_server.get("/api/tools")
        assert status == 200
        if data["tools"]:
            tool = data["tools"][0]
            assert "name" in tool
            assert "description" in tool
            assert "category" in tool
            assert "is_destructive" in tool


# ── POST Endpoint Tests ─────────────────────────────────────────────


@pytest.mark.unit
class TestPOSTEndpoints:
    """Tests for POST API endpoints via live HTTP requests."""

    def test_refresh_returns_system_data(self, live_server):
        """Test /api/refresh returns aggregated data."""
        status, data = live_server.post("/api/refresh")
        assert status == 200
        assert "system" in data
        assert "modules" in data
        assert "agents" in data
        assert "scripts" in data

    def test_execute_requires_script_name(self, live_server):
        """Test /api/execute returns 400 when script name is missing."""
        status, _data = live_server.post("/api/execute", {})
        assert status == 400

    def test_execute_rejects_path_traversal(self, live_server):
        """Test /api/execute returns 403 for path traversal."""
        status, _data = live_server.post(
            "/api/execute", {"script": "../../../etc/passwd"}
        )
        assert status == 403

    def test_execute_rejects_sibling_scripts_prefix(self, live_server):
        """Reject scripts that resolve beside, not inside, the scripts directory."""
        sibling_dir = live_server.root / "scripts_evil"
        sibling_dir.mkdir()
        (sibling_dir / "evil.py").write_text('print("should not run")\n')

        status, _data = live_server.post(
            "/api/execute", {"script": "../scripts_evil/evil.py"}
        )
        assert status == 403

    def test_execute_rejects_missing_script(self, live_server):
        """Test /api/execute returns 403 for non-existent script."""
        status, _data = live_server.post(
            "/api/execute", {"script": "nonexistent_script.py"}
        )
        assert status == 403

    def test_execute_runs_real_script(self, live_server):
        """Test /api/execute can run a real script."""
        script = live_server.root / "scripts" / "hello.py"
        script.write_text('print("hello from test")\n')

        status, data = live_server.post("/api/execute", {"script": "hello.py"})
        assert status == 200
        assert data["success"] is True
        assert "hello from test" in data["stdout"]

    def test_tests_run_endpoint(self, live_server):
        """Validation mode resolves without starting a recursive pytest run."""
        WebsiteServer._test_running = False
        WebsiteServer._test_thread = None
        status, data = live_server.post("/api/tests", {"validate_only": True})
        assert status == 200
        assert isinstance(data, dict)
        assert data.get("status") == "validated"
        assert data.get("worker_started") is False
        assert WebsiteServer._test_running is False
        assert WebsiteServer._test_thread is None

    def test_tests_run_worker_is_bounded_and_joined(self, live_server):
        """The real async path owns a small, explicitly joined worker."""
        test_dir = live_server.root / "tests" / "unit" / "fake_mod"
        test_dir.mkdir(parents=True)
        (test_dir / "test_smoke.py").write_text(
            "import time\n\ndef test_smoke():\n    time.sleep(0.5)\n"
        )
        WebsiteServer._test_running = False
        WebsiteServer._test_thread = None
        WebsiteServer._test_results = None

        status, data = live_server.post("/api/tests", {"module": "fake_mod"})
        assert status == 202
        assert data.get("status") == "running"

        test_thread = WebsiteServer._test_thread
        assert test_thread is not None
        test_thread.join(timeout=10)
        assert not test_thread.is_alive(), "Test worker did not finish"
        assert WebsiteServer._test_running is False
        assert WebsiteServer._test_thread is None
        assert WebsiteServer._test_results is not None
        assert WebsiteServer._test_results.get("passed") == 1


# ── Security Tests ──────────────────────────────────────────────────


@pytest.mark.unit
class TestOriginValidation:
    """Tests for CORS/CSRF origin validation with live server."""

    def test_valid_localhost_origin(self, live_server):
        """Test that localhost:8787 origin is accepted."""
        status, _data = live_server.post(
            "/api/refresh", {}, origin="http://localhost:8787"
        )
        assert status == 200

    def test_valid_127_origin(self, live_server):
        """Test that 127.0.0.1:8787 origin is accepted."""
        status, _data = live_server.post(
            "/api/refresh", {}, origin="http://127.0.0.1:8787"
        )
        assert status == 200

    def test_invalid_origin_rejected(self, live_server):
        """Test that evil.com origin is rejected with 403."""
        status, data = live_server.post("/api/refresh", {}, origin="http://evil.com")
        assert status == 403
        assert "error" in data

    def test_no_origin_accepted(self, live_server):
        """Test that requests without Origin header are accepted (curl/same-origin)."""
        status, _data = live_server.post("/api/refresh", {}, origin=None)
        assert status == 200

    @pytest.mark.parametrize("hostname", ["127.0.0.1", "localhost"])
    def test_same_origin_on_bound_port(self, live_server, hostname):
        authority = f"{hostname}:{live_server.port}"
        origin = f"http://{authority}"
        headers = {
            "Host": authority,
            "Origin": origin,
            "Content-Type": "application/json",
        }

        status, response_headers, body = live_server.request(
            "POST", "/api/tests", headers=headers, body=b'{"validate_only": true}'
        )
        assert status == 200
        assert json.loads(body)["worker_started"] is False
        assert response_headers["Access-Control-Allow-Origin"] == origin
        assert response_headers["Vary"] == "Origin"

        status, response_headers, body = live_server.request(
            "OPTIONS", "/api/tests", headers=headers
        )
        assert status == 204
        assert response_headers["Access-Control-Allow-Origin"] == origin
        assert body == b""

    def test_referer_on_bound_port(self, live_server):
        status, _, body = live_server.request(
            "POST",
            "/api/tests",
            headers={
                "Referer": f"{live_server.base}/output/website/health.html",
                "Content-Type": "application/json",
            },
            body=b'{"validate_only": true}',
        )
        assert status == 200
        assert json.loads(body)["worker_started"] is False

    def test_unlisted_origins_are_not_reflected_or_accepted(self, live_server):
        port = live_server.port
        for host, origin in (
            (f"127.0.0.1:{port}", f"http://localhost:{port}"),
            ("127.0.0.1:1", "http://127.0.0.1:1"),
            (f"dashboard.invalid:{port}", f"http://dashboard.invalid:{port}"),
        ):
            status, headers, body = live_server.request(
                "POST",
                "/api/tests",
                headers={"Host": host, "Origin": origin},
                body=b'{"validate_only": true}',
            )
            assert status == 403
            assert json.loads(body)["error"] == "Origin not allowed"
            assert headers["Access-Control-Allow-Origin"] != origin


# ── POST Error Handling ─────────────────────────────────────────────


@pytest.mark.unit
class TestPOSTErrorHandling:
    """Tests for POST handler error handling via live HTTP."""

    def test_execute_malformed_json(self, live_server):
        """Test /api/execute with malformed JSON returns 400."""
        req = Request(
            f"{live_server.base}/api/execute",
            data=b"not valid json",
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("Origin", "http://127.0.0.1:8787")
        try:
            with urlopen(req, timeout=10) as resp:
                status = resp.status
        except HTTPError as e:
            with e:
                status = e.code
        assert status == 400

    def test_chat_missing_content_returns_400(self, live_server):
        """Test /api/chat with empty body returns 400."""
        req = Request(
            f"{live_server.base}/api/chat",
            data=b"",
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("Content-Length", "0")
        req.add_header("Origin", "http://127.0.0.1:8787")
        try:
            with urlopen(req, timeout=10) as resp:
                status = resp.status
        except HTTPError as e:
            with e:
                status = e.code
        assert status == 400


# ── Config Save Tests ───────────────────────────────────────────────


@pytest.mark.unit
class TestConfigSave:
    """Tests for handle_config_save() via live HTTP."""

    def test_successful_save(self, live_server):
        """Test saving config content returns success."""
        # Create a file to save into
        (live_server.root / "test_config.toml").write_text("original")

        status, data = live_server.post(
            "/api/config",
            {"filename": "test_config.toml", "content": "[updated]\nkey = true\n"},
        )
        assert status == 200
        assert data.get("success") is True

        # Verify actual file was updated
        assert "[updated]" in (live_server.root / "test_config.toml").read_text()

    def test_empty_content_save_is_allowed(self, live_server):
        """Saving an intentionally empty config file should not be treated as missing content."""
        target = live_server.root / "empty_config.toml"
        target.write_text("original")

        status, data = live_server.post(
            "/api/config",
            {"filename": "empty_config.toml", "content": ""},
        )
        assert status == 200
        assert data.get("success") is True
        assert target.read_text() == ""

    def test_missing_filename_returns_400(self, live_server):
        """Test that missing filename returns 400."""
        status, _data = live_server.post("/api/config", {})
        assert status == 400

    def test_traversal_returns_403(self, live_server):
        """Test that path traversal in filename returns 403."""
        status, _data = live_server.post(
            "/api/config",
            {"filename": "../../etc/passwd", "content": "evil"},
        )
        assert status == 403


# ── Chat Endpoint Tests (Ollama mocked — external service) ──────────


@pytest.mark.unit
class TestChatEndpoint:
    """Tests for /api/chat — uses real Ollama when available, skips otherwise."""

    @pytest.mark.requires_ollama
    @_skip_no_ollama
    def test_chat_forwards_to_ollama(self, live_server):
        """Test that chat endpoint proxies to Ollama successfully."""
        status, data = live_server.post(
            "/api/chat", {"message": "Hello", "model": _OLLAMA_MODEL}, timeout=90
        )
        assert status == 200
        assert data["success"] is True
        assert len(data.get("response", "")) > 0

    @pytest.mark.requires_ollama
    @_skip_no_ollama
    def test_chat_uses_default_model(self, live_server):
        """Test that chat endpoint uses an available model."""
        status, data = live_server.post(
            "/api/chat", {"message": "Hello", "model": _OLLAMA_MODEL}, timeout=90
        )
        assert status == 200
        assert data["success"] is True

    def test_chat_connection_error_returns_503(self, live_server, local_upstream):
        status, data = live_server.post(
            "/api/chat", {"message": "Hello", "model": "local"}
        )
        assert status == 503
        assert "error" in data


# ── Awareness Summary Tests (Ollama mocked) ─────────────────────────


@pytest.mark.unit
class TestAwarenessSummary:
    """Tests for /api/awareness/summary — uses real Ollama when available."""

    @pytest.mark.requires_ollama
    @_skip_no_ollama
    def test_ollama_success(self, live_server):
        """Test successful AI summary generation."""
        status, data = live_server.post(
            "/api/awareness/summary", {"model": _OLLAMA_MODEL}, timeout=90
        )
        assert status == 200
        assert data["success"] is True
        assert "summary" in data

    @pytest.mark.requires_ollama
    @_skip_no_ollama
    def test_awareness_summary_uses_default_model(self, live_server):
        """Test that awareness summary uses an available model."""
        status, data = live_server.post(
            "/api/awareness/summary", {"model": _OLLAMA_MODEL}, timeout=90
        )
        assert status == 200
        assert data["success"] is True

    def test_connection_error_returns_503(self, live_server, local_upstream):
        status, data = live_server.post("/api/awareness/summary", {"model": "llama3"})
        assert status == 503
        assert "error" in data

    def test_missing_body_returns_400(self, live_server):
        """Test that empty POST body returns 400."""
        req = Request(
            f"{live_server.base}/api/awareness/summary",
            data=b"",
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("Content-Length", "0")
        req.add_header("Origin", "http://127.0.0.1:8787")
        try:
            with urlopen(req, timeout=10) as resp:
                status = resp.status
        except HTTPError as e:
            with e:
                status = e.code
        assert status == 400


# ── Routing Tests ───────────────────────────────────────────────────


@pytest.mark.unit
class TestRouting:
    """Tests for GET/POST routing dispatch via live HTTP."""

    def test_get_status_routes_correctly(self, live_server):
        """Test that GET /api/status resolves."""
        status, _ = live_server.get("/api/status")
        assert status == 200

    def test_get_health_routes_correctly(self, live_server):
        """Test that GET /api/health resolves."""
        status, _ = live_server.get("/api/health")
        assert status == 200

    def test_post_execute_routes_correctly(self, live_server):
        """Test that POST /api/execute resolves (even with invalid body)."""
        status, _ = live_server.post("/api/execute", {})
        assert status == 400  # Missing script name, but routed correctly

    def test_post_tests_routes_correctly(self, live_server):
        """Test that validation routing never leaves a test worker behind."""
        WebsiteServer._test_running = False
        WebsiteServer._test_thread = None
        status, data = live_server.post("/api/tests", {"validate_only": True})
        assert status == 200
        assert data.get("status") == "validated"
        assert data.get("worker_started") is False
        assert WebsiteServer._test_running is False
        assert WebsiteServer._test_thread is None

    @pytest.mark.parametrize("path", ["/api", "/api/nonexistent", "/api/configuration"])
    def test_unknown_api_returns_actionable_json(self, live_server, path):
        headers = {"Origin": live_server.base}
        url = f"{path}?ignored=1"
        get_response = live_server.request("GET", url, headers=headers)
        post_response = live_server.request("POST", url, headers=headers)
        for status, response_headers, body in (get_response, post_response):
            assert status == 404
            assert response_headers["Content-Type"] == "application/json"
            assert response_headers["Content-Length"] == str(len(body))
            assert response_headers["Access-Control-Allow-Origin"] == live_server.base
            assert response_headers["Vary"] == "Origin"
            data = json.loads(body)
            assert path in data["error"]
            assert "/api/status" in data["hint"]

        head_status, head_headers, head_body = live_server.request(
            "HEAD", path, headers=headers
        )
        get_status, get_headers, _ = get_response
        assert head_status == get_status
        assert head_headers["Content-Type"] == get_headers["Content-Type"]
        assert head_headers["Content-Length"] == get_headers["Content-Length"]
        assert head_body == b""

    def test_head_matches_api_get(self, live_server):
        get_status, get_headers, body = live_server.request("GET", "/api/config")
        head_status, head_headers, head_body = live_server.request(
            "HEAD", "/api/config"
        )
        assert head_status == get_status == 200
        assert head_headers["Content-Type"] == get_headers["Content-Type"]
        assert head_headers["Content-Length"] == str(len(body))
        assert head_body == b""

    def test_get_trust_status_routes_correctly(self, live_server):
        """Test that GET /api/trust/status resolves."""
        status, _ = live_server.get("/api/trust/status")
        assert status == 200

    def test_post_pai_action_routes_correctly(self, live_server):
        """Test that POST /api/pai/action resolves (even with invalid body)."""
        status, _ = live_server.post("/api/pai/action", {})
        assert status == 400  # Empty action, but routed correctly

    def test_get_dispatch_status_routes_correctly(self, live_server):
        """Test that GET /api/agent/dispatch/status resolves."""
        WebsiteServer._dispatch_orch = None
        status, _ = live_server.get("/api/agent/dispatch/status")
        assert status == 200


# ── Static Site Tests ───────────────────────────────────────────────


@pytest.mark.unit
class TestStaticSite:
    def test_pages_and_assets_use_project_not_cwd(
        self, live_server, generated_site, tmp_path, monkeypatch
    ):
        cwd = tmp_path / "different-cwd"
        other_site = cwd / "output" / "website"
        other_site.mkdir(parents=True)
        (other_site / "index.html").write_text(
            "<p>Not the dashboard</p>", encoding="utf-8"
        )
        (cwd / "cwd-only.html").write_text("<p>Private</p>", encoding="utf-8")
        monkeypatch.chdir(cwd)

        for method in ("GET", "HEAD"):
            status, headers, body = live_server.request(method, "/?view=compact")
            assert status == 302
            assert headers["Location"] == "/output/website/index.html?view=compact"
            assert headers["Content-Length"] == "0"
            assert body == b""

        for url, file, content_type in (
            ("/output/website/", "index.html", "text/html"),
            ("/output/website/index.html", "index.html", "text/html"),
            ("/output/website/tools.html", "tools.html", "text/html"),
            (
                "/output/website/assets/css/style.css?v=1",
                "assets/css/style.css",
                "text/css",
            ),
        ):
            data = (generated_site / file).read_bytes()
            for method in ("GET", "HEAD"):
                status, headers, body = live_server.request(method, url)
                assert status == 200
                assert headers["Content-Type"] == content_type
                assert headers["Content-Length"] == str(len(data))
                assert body == (data if method == "GET" else b"")
        assert live_server.request("GET", "/cwd-only.html")[0] == 404

    def test_documented_local_routes(self, live_server, generated_site):
        status, headers, _ = live_server.request("GET", "/tools")
        assert status == 302
        assert headers["Location"] == "/output/website/tools.html"
        status, headers, _ = live_server.request("HEAD", "/tests")
        assert status == 302
        assert headers["Location"] == "/output/website/health.html#run-tests-btn"

        report = live_server.root / "docs" / "manuscript" / "technical-report.html"
        report.parent.mkdir(parents=True)
        report.write_text(
            '<a href="../../output/paper.html">Report</a>\n', encoding="utf-8"
        )
        paper = generated_site.parent / "paper.html"
        paper.write_text("<h1>Semantic report</h1>\n", encoding="utf-8")
        pdf = generated_site.parent / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4\n")
        for url, file in (
            ("/docs/manuscript/technical-report.html", report),
            ("/output/paper.html", paper),
            ("/output/paper.pdf", pdf),
        ):
            status, _, body = live_server.request("GET", url)
            assert status == 200
            assert body == file.read_bytes()

    def test_static_scope_blocks_listings_and_escapes(
        self, live_server, generated_site
    ):
        private_file = live_server.root / "README.md"
        (generated_site / "escaped.html").symlink_to(private_file)
        nested = generated_site / "nested"
        nested.mkdir()
        (nested / "index.html").symlink_to(private_file)
        (generated_site.parent / "private.html").write_text("Private", encoding="utf-8")

        for path in (
            "/README.md",
            "/pyproject.toml",
            "/output/private.html",
            "/output/website/assets/",
            "/output/website/nested/",
            "/output/website/escaped.html",
            "/output/website/../private.html",
            "/output/website/%2e%2e/private.html",
        ):
            status, _, body = live_server.request("GET", path)
            assert status == 404
            assert b"Test Project" not in body

    def test_missing_site_error_does_not_follow_external_output(self, live_server):
        path = "/output/website/index.html"
        status, headers, body = live_server.request("GET", path)
        assert status == 404
        assert b"scripts/website/launch_dashboard.py" in body
        head_status, head_headers, head_body = live_server.request("HEAD", path)
        assert head_status == status
        assert head_headers["Content-Type"] == headers["Content-Type"]
        assert head_headers["Content-Length"] == headers["Content-Length"]
        assert head_body == b""

        unrelated = live_server.root / "unrelated"
        unrelated_site = unrelated / "website"
        unrelated_site.mkdir(parents=True)
        (unrelated_site / "index.html").write_text("Private", encoding="utf-8")
        (live_server.root / "output").symlink_to(unrelated, target_is_directory=True)

        status, _, body = live_server.request("GET", path)
        assert status == 404
        assert b"Private" not in body

    def test_explicit_directory_retains_direct_file_serving(self, tmp_path):
        root = _build_project(tmp_path / "project")
        public = tmp_path / "public"
        public.mkdir()
        page = public / "index.html"
        page.write_text("<h1>Explicit output</h1>\n", encoding="utf-8")
        (public / "escaped.html").symlink_to(root / "README.md")
        canonical_page = root / "output" / "website" / "index.html"
        canonical_page.parent.mkdir(parents=True)
        canonical_page.write_text("<h1>Canonical dashboard</h1>\n", encoding="utf-8")

        server = _LiveServer(root, directory=public)
        try:
            status, _, body = server.request("GET", "/index.html")
            assert status == 200
            assert body == page.read_bytes()
            assert server.request("GET", "/escaped.html")[0] == 404

            status, _, body = server.request("GET", "/output/website/index.html")
            assert status == 200
            assert body == canonical_page.read_bytes()
        finally:
            server.shutdown()


# ── CORS Preflight Tests ────────────────────────────────────────────


@pytest.mark.unit
class TestCORSPreflight:
    """Tests for do_OPTIONS CORS preflight handler."""

    def test_options_returns_204(self, live_server):
        """Test that OPTIONS request returns 204 No Content."""
        conn = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=10)
        try:
            conn.request(
                "OPTIONS", "/api/status", headers={"Origin": "http://localhost:8787"}
            )
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 204
        finally:
            conn.close()

    def test_options_has_cors_headers(self, live_server):
        """Test that OPTIONS response includes CORS headers."""
        conn = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=10)
        try:
            conn.request(
                "OPTIONS", "/api/status", headers={"Origin": "http://localhost:8787"}
            )
            resp = conn.getresponse()
            resp.read()
            assert {"GET", "HEAD", "POST", "OPTIONS"} <= set(
                resp.getheader("Access-Control-Allow-Methods", "").split(", ")
            )
            assert "Content-Type" in resp.getheader("Access-Control-Allow-Headers", "")
            assert (
                resp.getheader("Access-Control-Allow-Origin") == "http://localhost:8787"
            )
        finally:
            conn.close()

    def test_options_on_any_path(self, live_server):
        """Test that OPTIONS works on any API path."""
        conn = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=10)
        try:
            conn.request("OPTIONS", "/api/chat")
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 204
        finally:
            conn.close()


# ── Ollama Edge Cases ───────────────────────────────────────────────


@pytest.mark.unit
class TestOllamaEdgeCases:
    """Exercise real connection refusal and read timeouts on loopback."""

    def test_chat_timeout_returns_error(self, live_server, local_upstream):
        local_upstream.listen()
        status, data = live_server.post(
            "/api/chat", {"message": "Hello", "model": "local"}
        )
        assert status == 504
        assert "error" in data

    def test_awareness_timeout_returns_error(self, live_server, local_upstream):
        local_upstream.listen()
        status, data = live_server.post("/api/awareness/summary", {"model": "llama3"})
        assert status == 504
        assert "error" in data


# ── JSON Response Headers Tests ─────────────────────────────────────


@pytest.mark.unit
class TestResponseHeaders:
    """Tests verifying CORS headers are present on JSON responses."""

    def test_json_response_has_cors_headers(self, live_server):
        """Test that JSON API responses include proper CORS headers."""
        import http.client

        # The default _LiveServer origin injection uses 127.0.0.1,
        # but the server may reflect or normalize. We verify it sets one.
        conn = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=10)
        try:
            conn.request(
                "GET", "/api/status", headers={"Origin": "http://127.0.0.1:8787"}
            )
            resp = conn.getresponse()
            resp.read()
            origin = resp.getheader("Access-Control-Allow-Origin")
            assert origin in ("http://127.0.0.1:8787", "http://localhost:8787", "*")
            assert {"GET", "HEAD", "POST", "OPTIONS"} <= set(
                resp.getheader("Access-Control-Allow-Methods", "").split(", ")
            )
            if getattr(resp, "getheader", lambda k, d="": "")(
                "Access-Control-Allow-Headers"
            ):
                assert "Content-Type" in resp.getheader(
                    "Access-Control-Allow-Headers", ""
                )
            # The content type returned by live_server for /api/status is json
            assert "application/json" in resp.getheader("Content-Type", "")
        finally:
            conn.close()

    def test_error_response_has_cors_headers(self, live_server):
        """Test that JSON error responses also include CORS headers."""
        conn = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=10)
        try:
            # Config get with a traversal attack path — returns JSON error with CORS headers
            conn.request(
                "GET",
                "/api/config/%2F..%2Fetc%2Fpasswd",
                headers={"Origin": "http://localhost:8787"},
            )
            resp = conn.getresponse()
            resp.read()
            # JSON error responses via send_json_response include CORS headers
            assert (
                resp.getheader("Access-Control-Allow-Origin") == "http://localhost:8787"
            )
        finally:
            conn.close()


# ── Trust Status Endpoint Tests ──────────────────────────────────────


@pytest.mark.unit
class TestTrustStatusEndpoint:
    """Tests for GET /api/trust/status."""

    def test_returns_200(self, live_server):
        """GET /api/trust/status returns HTTP 200."""
        status, _data = live_server.get("/api/trust/status")
        assert status == 200

    def test_response_has_counts_dict_with_required_keys(self, live_server):
        """Response includes counts dict with untrusted/verified/trusted keys >= 0."""
        status, data = live_server.get("/api/trust/status")
        assert status == 200
        assert isinstance(data, dict)
        assert "counts" in data
        counts = data["counts"]
        for key in ("untrusted", "verified", "trusted"):
            assert key in counts
            assert isinstance(counts[key], int)
            assert counts[key] >= 0

    def test_response_has_total_tools_int(self, live_server):
        """Response includes total_tools as a non-negative integer."""
        status, data = live_server.get("/api/trust/status")
        assert status == 200
        assert "total_tools" in data
        assert isinstance(data["total_tools"], int)
        assert data["total_tools"] >= 0


# ── PAI Action Endpoint Tests ────────────────────────────────────────


@pytest.mark.unit
class TestPaiActionEndpoint:
    """Tests for POST /api/pai/action."""

    def test_empty_action_returns_400(self, live_server):
        """POST with empty action string returns 400 with success=False."""
        status, data = live_server.post("/api/pai/action", {})
        assert status == 400
        assert isinstance(data, dict)
        assert data.get("success") is False

    def test_unknown_action_returns_400(self, live_server):
        """POST with unrecognised action returns 400 with success=False."""
        status, data = live_server.post("/api/pai/action", {"action": "foobar"})
        assert status == 400
        assert data.get("success") is False

    def test_verify_action_returns_correct_shape(self, live_server):
        """verify action returns 200 with integer modules/tools_total/promoted."""
        status, data = live_server.post("/api/pai/action", {"action": "verify"})
        assert status == 200
        assert data.get("success") is True
        result = data.get("result", {})
        assert isinstance(result.get("modules"), int)
        assert isinstance(result.get("tools_total"), int)
        assert isinstance(result.get("promoted"), int)
        assert "trust_counts" in data

    def test_trust_action_returns_200(self, live_server):
        """trust action returns 200 with success=True."""
        status, data = live_server.post("/api/pai/action", {"action": "trust"})
        assert status == 200
        assert data.get("success") is True

    def test_reset_action_returns_200_with_reset_message(self, live_server):
        """reset action returns 200 and result message contains 'reset'."""
        status, data = live_server.post("/api/pai/action", {"action": "reset"})
        assert status == 200
        assert data.get("success") is True
        result = data.get("result", {})
        assert "reset" in str(result.get("message", "")).lower()

    def test_status_action_returns_200(self, live_server):
        """status action returns 200 with success=True."""
        status, data = live_server.post("/api/pai/action", {"action": "status"})
        assert status == 200
        assert data.get("success") is True

    def test_add_memory_empty_content_returns_400(self, live_server):
        """add_memory with empty content returns 400 with success=False."""
        status, data = live_server.post(
            "/api/pai/action", {"action": "add_memory", "content": ""}
        )
        assert status == 400
        assert data.get("success") is False

    @_skip_no_agentic_memory
    def test_add_memory_with_content_returns_200(
        self, live_server, tmp_path, monkeypatch
    ):
        """add_memory with non-empty content returns 200 with success=True."""
        # memory_put stores into ./memory.db; the server thread shares the CWD.
        monkeypatch.chdir(tmp_path)
        status, data = live_server.post(
            "/api/pai/action", {"action": "add_memory", "content": "test note"}
        )
        assert status == 200
        assert data.get("success") is True


# ── PAI Action New Backends Tests ────────────────────────────────────


@pytest.mark.unit
class TestPaiActionNewBackends:
    """Tests for the analyze, search, and docs PAI actions."""

    def test_analyze_action_returns_200(self, live_server):
        """analyze action returns 200 with success=True."""
        status, data = live_server.post("/api/pai/action", {"action": "analyze"})
        assert status == 200
        assert data.get("success") is True

    def test_analyze_result_has_module_counts(self, live_server):
        """analyze result includes total_modules and active_modules."""
        status, data = live_server.post("/api/pai/action", {"action": "analyze"})
        assert status == 200
        result = data.get("result", {})
        assert "total_modules" in result
        assert "active_modules" in result
        assert isinstance(result["total_modules"], int)
        assert isinstance(result["active_modules"], int)

    def test_search_without_query_returns_400(self, live_server):
        """search action without 'query' field returns 400 with success=False."""
        status, data = live_server.post("/api/pai/action", {"action": "search"})
        assert status == 400
        assert data.get("success") is False

    def test_search_with_query_returns_200(self, live_server):
        """search with a valid query returns 200 and hits list."""
        status, data = live_server.post(
            "/api/pai/action", {"action": "search", "query": "fake"}
        )
        assert status == 200
        assert data.get("success") is True
        result = data.get("result", {})
        assert "hits" in result
        assert "count" in result
        assert isinstance(result["hits"], list)
        assert isinstance(result["count"], int)

    def test_search_special_chars_treated_as_literal(self, live_server):
        """search with regex special chars returns 200 — re.escape() prevents ReDoS."""
        status, data = live_server.post(
            "/api/pai/action", {"action": "search", "query": "[invalid"}
        )
        assert status == 200
        assert data.get("success") is True

    def test_docs_without_module_returns_400(self, live_server):
        """docs action without 'module' field returns 400 with success=False."""
        status, data = live_server.post("/api/pai/action", {"action": "docs"})
        assert status == 400
        assert data.get("success") is False

    def test_docs_unknown_module_returns_404(self, live_server):
        """docs action with non-existent module returns 404 with success=False."""
        status, data = live_server.post(
            "/api/pai/action", {"action": "docs", "module": "nonexistent_module_xyz"}
        )
        assert status == 404
        assert data.get("success") is False

    def test_docs_known_module_returns_200(self, live_server):
        """docs action with the live server's fake_mod returns 200 and a result dict."""
        status, data = live_server.post(
            "/api/pai/action", {"action": "docs", "module": "fake_mod"}
        )
        assert status == 200
        assert data.get("success") is True
        result = data.get("result", {})
        assert isinstance(result, dict)


# ── Agent Dispatch Status Endpoint Tests ─────────────────────────────


@pytest.mark.unit
class TestAgentDispatchStatusEndpoint:
    """Tests for GET /api/agent/dispatch/status."""

    def test_returns_200(self, live_server):
        """GET /api/agent/dispatch/status returns HTTP 200."""
        WebsiteServer._dispatch_orch = None
        status, _data = live_server.get("/api/agent/dispatch/status")
        assert status == 200

    def test_active_is_false_when_no_orch(self, live_server):
        """active=False when no orchestrator has been started."""
        WebsiteServer._dispatch_orch = None
        status, data = live_server.get("/api/agent/dispatch/status")
        assert status == 200
        assert data.get("active") is False

    def test_turns_list_always_present(self, live_server):
        """Response always includes a turns list even when inactive."""
        WebsiteServer._dispatch_orch = None
        status, data = live_server.get("/api/agent/dispatch/status")
        assert status == 200
        assert "turns" in data
        assert isinstance(data["turns"], list)


# ── Agent Dispatch Endpoint Tests ────────────────────────────────────


@pytest.mark.unit
class TestAgentDispatchEndpoint:
    """Tests for POST /api/agent/dispatch."""

    def test_empty_body_returns_400(self, live_server):
        """POST with Content-Length 0 returns 400."""
        conn = http.client.HTTPConnection("127.0.0.1", live_server.port, timeout=10)
        try:
            conn.request(
                "POST",
                "/api/agent/dispatch",
                body=b"",
                headers={
                    "Content-Type": "application/json",
                    "Content-Length": "0",
                    "Origin": "http://127.0.0.1:8787",
                },
            )
            resp = conn.getresponse()
            resp.read()
            assert resp.status == 400
        finally:
            conn.close()

    def test_with_prompt_returns_dict(self, live_server, monkeypatch):
        """POST starts a dispatch and leaves no worker thread behind."""
        monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:1")
        WebsiteServer._dispatch_orch = None
        WebsiteServer._dispatch_thread = None
        status, data = live_server.post("/api/agent/dispatch", {"prompt": "hello"})
        assert status == 200
        assert isinstance(data, dict)
        assert data.get("success") is True
        assert "channel" in data

        dispatch_thread = WebsiteServer._dispatch_thread
        assert dispatch_thread is not None
        # Each agent retries the unreachable LLM with 0.5 s + 1 s backoff, so
        # the run takes several seconds; a macOS runner needed more than 10.
        # join() returns as soon as the thread ends, so the ceiling is free.
        dispatch_thread.join(timeout=120)
        assert not dispatch_thread.is_alive()

    def test_running_thread_returns_429(self, live_server):
        """Already-running dispatch thread returns 429."""
        # Create a live thread using an event to control its lifetime
        stop_event = threading.Event()

        def _keep_alive():
            stop_event.wait(timeout=10)

        t = threading.Thread(target=_keep_alive, daemon=True)
        t.start()
        try:
            WebsiteServer._dispatch_thread = t
            status, _data = live_server.post("/api/agent/dispatch", {"prompt": "hello"})
            assert status == 429
        finally:
            stop_event.set()
            t.join(timeout=2)
            WebsiteServer._dispatch_thread = None


# ── Agent Dispatch Stop Endpoint Tests ───────────────────────────────


@pytest.mark.unit
class TestAgentDispatchStopEndpoint:
    """Tests for POST /api/agent/dispatch/stop."""

    def test_no_active_dispatch_returns_200(self, live_server):
        """POST when no dispatch is active returns 200 with success=True."""
        WebsiteServer._dispatch_orch = None
        status, data = live_server.post("/api/agent/dispatch/stop", {})
        assert status == 200
        assert data.get("success") is True

    def test_stop_clears_orch(self, live_server):
        """POST stop clears WebsiteServer._dispatch_orch to None."""

        class _DummyOrch:
            pass

        WebsiteServer._dispatch_orch = _DummyOrch()
        status, data = live_server.post("/api/agent/dispatch/stop", {})
        assert status == 200
        assert data.get("success") is True
        assert WebsiteServer._dispatch_orch is None

    def test_response_always_has_message_field(self, live_server):
        """Response always includes a message field."""
        WebsiteServer._dispatch_orch = None
        status, data = live_server.post("/api/agent/dispatch/stop", {})
        assert status == 200
        assert "message" in data


# ── Telemetry Endpoint Tests ──────────────────────────────────────────


@pytest.mark.unit
class TestTelemetryEndpoint:
    """Tests for GET /api/telemetry."""

    def test_returns_200(self, live_server):
        """GET /api/telemetry returns HTTP 200."""
        status, _data = live_server.get("/api/telemetry")
        assert status == 200

    def test_response_has_status_field(self, live_server):
        """Response is a dict with a status field."""
        status, data = live_server.get("/api/telemetry")
        assert status == 200
        assert isinstance(data, dict)
        assert "status" in data

    def test_response_has_metric_names_list(self, live_server):
        """Response includes metric_names as a list."""
        status, data = live_server.get("/api/telemetry")
        assert status == 200
        assert "metric_names" in data
        assert isinstance(data["metric_names"], list)

    def test_response_has_dashboards_list(self, live_server):
        """Response includes dashboards as a list."""
        status, data = live_server.get("/api/telemetry")
        assert status == 200
        assert "dashboards" in data
        assert isinstance(data["dashboards"], list)

    def test_response_has_total_metrics_int(self, live_server):
        """Response includes total_metrics as a non-negative integer."""
        status, data = live_server.get("/api/telemetry")
        assert status == 200
        assert "total_metrics" in data
        assert isinstance(data["total_metrics"], int)
        assert data["total_metrics"] >= 0


# ── Security Posture Endpoint Tests ──────────────────────────────────


@pytest.mark.unit
class TestSecurityPostureEndpoint:
    """Tests for GET /api/security/posture."""

    def test_returns_200(self, live_server):
        """GET /api/security/posture returns HTTP 200."""
        status, _data = live_server.get("/api/security/posture")
        assert status == 200

    def test_response_has_status_field(self, live_server):
        """Response is a dict with a status field."""
        status, data = live_server.get("/api/security/posture")
        assert status == 200
        assert isinstance(data, dict)
        assert "status" in data

    def test_risk_score_in_range_when_ok(self, live_server):
        """risk_score is 0–100 when status is ok."""
        status, data = live_server.get("/api/security/posture")
        assert status == 200
        if data.get("status") == "ok":
            assert "risk_score" in data
            assert isinstance(data["risk_score"], (int, float))
            assert 0 <= data["risk_score"] <= 100

    def test_compliance_rate_present_when_ok(self, live_server):
        """compliance_rate present when status is ok."""
        status, data = live_server.get("/api/security/posture")
        assert status == 200
        if data.get("status") == "ok":
            assert "compliance_rate" in data
