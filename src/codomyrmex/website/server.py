"""HTTP server with REST API endpoints for the Codomyrmex website.

Provides WebsiteServer, an enhanced HTTP request handler that serves
static files and exposes API endpoints for modules, agents, scripts,
configuration, documentation, pipelines, health monitoring, test
execution, and Ollama chat proxy.

Endpoint handler logic is split into focused handler mixins:
- APIHandler   -- /api/* routes for modules, agents, scripts, config, etc.
- HealthHandler -- /health, /status, /telemetry, /security/posture
- ProxyHandler -- Ollama chat proxy and awareness summary
"""

import http.server
import json
import os
import threading
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit, urlunsplit

from codomyrmex.config_management.defaults import (
    DEFAULT_CORS_ALLOWED_ORIGINS,
    DEFAULT_CORS_ORIGINS,
)
from codomyrmex.logging_monitoring import get_logger

from .data_provider import DataProvider
from .handlers import APIHandler, HealthHandler, ProxyHandler

logger = get_logger(__name__)

# Configuration from environment variables
_CORS_ORIGINS = os.getenv(
    "CODOMYRMEX_CORS_ORIGINS",
    DEFAULT_CORS_ORIGINS
    + ","
    + os.getenv("CORS_ALLOWED_ORIGINS", DEFAULT_CORS_ALLOWED_ORIGINS),
)

# Allowed origins for CORS/CSRF validation. Keep an ordered tuple for deterministic
# fallback headers and a set for membership checks.
_ALLOWED_ORIGINS_ORDERED = tuple(
    origin
    for origin in map(str.strip, _CORS_ORIGINS.split(","))
    if origin and "\r" not in origin and "\n" not in origin
)
_ALLOWED_ORIGINS = frozenset(_ALLOWED_ORIGINS_ORDERED)

_SITE_DIRECTORY = Path("output/website")
_SITE_MOUNT = f"/{_SITE_DIRECTORY.as_posix()}/"
_SITE_INDEX = f"{_SITE_MOUNT}index.html"
_PAGE_ALIASES = {
    "/index.html": "index.html",
    "/tests": "health.html#run-tests-btn",
    **{
        f"/{page}": f"{page}.html"
        for page in (
            "agents",
            "awareness",
            "chat",
            "config",
            "dispatch",
            "docs",
            "health",
            "modules",
            "scripts",
            "telemetry",
            "tools",
        )
    },
}
_PUBLIC_REPORT_FILES = frozenset(
    {
        "/docs/manuscript/technical-report.html",
        "/output/paper.html",
        "/output/paper.pdf",
    }
)


def _is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def _resolve_within(path: Path, boundary: Path) -> Path | None:
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        # Unresolvable paths (including symlink loops) are not static resources.
        return None
    return resolved if resolved.is_relative_to(boundary) else None


class WebsiteServer(
    APIHandler,
    HealthHandler,
    ProxyHandler,
    http.server.SimpleHTTPRequestHandler,
):
    """
    Enhanced HTTP server that supports API endpoints for dynamic functionality.

    Method implementations are provided by handler mixins:
    - APIHandler: modules, agents, scripts, config, docs, tests, PAI, dispatch
    - HealthHandler: status, health, telemetry, security posture, awareness, LLM config
    - ProxyHandler: Ollama chat proxy, awareness summary
    """

    # Class-level configuration to be set before starting the server
    root_dir: Path = Path()
    data_provider: DataProvider | None = None
    _test_lock = threading.Lock()
    _test_running = False
    _test_thread: threading.Thread | None = None
    _dispatch_lock = threading.Lock()
    _dispatch_orch: Any = None
    _dispatch_thread: threading.Thread | None = None

    def __init__(
        self, *args, directory: str | os.PathLike[str] | None = None, **kwargs
    ):
        self._explicit_directory = (
            Path(directory).resolve() if directory is not None else None
        )
        super().__init__(
            *args,
            directory=self._explicit_directory or self.root_dir / _SITE_DIRECTORY,
            **kwargs,
        )

    def translate_path(self, path: str) -> str:
        """Map static URLs to contained files, never to the process CWD."""
        url_path = urlsplit(path).path
        decoded_path = unquote(url_path)
        if (
            "\0" in decoded_path
            or "\\" in decoded_path
            or ".." in decoded_path.split("/")
        ):
            return ""

        if decoded_path.startswith(_SITE_MOUNT):
            directory = self.root_dir.resolve() / _SITE_DIRECTORY
            relative_path = decoded_path.removeprefix(_SITE_MOUNT)
        elif decoded_path in _PUBLIC_REPORT_FILES:
            report = self.root_dir.resolve() / decoded_path.lstrip("/")
            if _resolve_within(report, report) == report and report.is_file():
                return str(report)
            return ""
        elif self._explicit_directory is not None and not _is_api_path(decoded_path):
            directory = self._explicit_directory
            relative_path = decoded_path
        else:
            return ""

        target = _resolve_within(directory / relative_path.lstrip("/"), directory)
        if target is None:
            return ""
        if target.is_file():
            return "" if decoded_path.endswith("/") else str(target)
        if target.is_dir():
            # The base handler may redirect to add a slash, but must never
            # search for an unchecked directory index or list its contents.
            for name in ("index.html", "index.htm"):
                index = _resolve_within(target / name, directory)
                if index is not None and index.is_file():
                    return str(index if url_path.endswith("/") else target)
        return ""

    def _serve_static(self, path: str, query: str) -> None:
        if path in ("/", _SITE_MOUNT.removesuffix("/")):
            page = "index.html"
        else:
            page = _PAGE_ALIASES.get(path) if self._explicit_directory is None else None
        if page is not None:
            filename, _, fragment = page.partition("#")
            self.send_response(302)
            self.send_header(
                "Location",
                urlunsplit(("", "", f"{_SITE_MOUNT}{filename}", query, fragment)),
            )
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.command == "HEAD":
            super().do_HEAD()
        else:
            super().do_GET()

    def send_error(
        self, code: int, message: str | None = None, explain: str | None = None
    ) -> None:
        """Give missing dashboard entry points an actionable HTML error."""
        if (
            code == 404
            and self.command in ("GET", "HEAD")
            and urlsplit(self.path).path in (_SITE_MOUNT, _SITE_INDEX)
        ):
            message = "Generated dashboard unavailable"
            explain = "Run scripts/website/launch_dashboard.py to build the dashboard."
        super().send_error(code, message, explain)

    def _is_allowed_origin(self, origin: str) -> bool:
        if origin in _ALLOWED_ORIGINS:
            return True
        if not origin.startswith("http://"):
            return False

        # A dynamic exception is only for the exact origin of this loopback
        # connection, not another host or port supplied in Origin or Host.
        local_host, port, *_ = self.connection.getsockname()
        address = ip_address(local_host)
        if not address.is_loopback:
            return False
        host = self.headers.get("Host", "").lower()
        numeric_host = f"[{address}]" if address.version == 6 else str(address)
        port_suffix = f":{port}"
        if port == 80:
            host = host.removesuffix(port_suffix)
            origin = origin.removesuffix(port_suffix)
            port_suffix = ""
        return (
            host in (f"localhost{port_suffix}", f"{numeric_host}{port_suffix}")
            and origin == f"http://{host}"
        )

    def _cors_origin(self) -> str:
        """Return a valid request origin, or the configured fallback."""
        origin = self.headers.get("Origin", "")
        if self._is_allowed_origin(origin):
            return origin
        return _ALLOWED_ORIGINS_ORDERED[0] if _ALLOWED_ORIGINS_ORDERED else "null"

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", self._cors_origin())
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Origin")
        self.send_header("Vary", "Origin")

    def do_OPTIONS(self) -> None:
        """Handle CORS preflight requests."""
        self.send_response(204)
        self._send_cors_headers()
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def _validate_origin(self) -> bool:
        """Check Origin, if available, or the origin of the Referer."""
        origin = self.headers.get("Origin", "")
        if origin:
            return self._is_allowed_origin(origin)
        referer = self.headers.get("Referer", "")
        if referer:
            try:
                parsed = urlsplit(referer)
            except ValueError:
                return False
            return self._is_allowed_origin(f"{parsed.scheme}://{parsed.netloc}")
        # No Origin/Referer = same-origin request or curl — allow
        return True

    def _send_api_not_found(self, path: str) -> None:
        self.send_json_response(
            {
                "error": f"API endpoint not found: {path}",
                "hint": (
                    "Check the HTTP method and path. "
                    "Try GET /api/status to verify the dashboard API."
                ),
            },
            status=404,
        )

    def do_POST(self) -> None:
        """Handle POST requests -- dispatch to handler mixins."""
        if not self._validate_origin():
            self.send_json_response({"error": "Origin not allowed"}, status=403)
            return

        parsed_path = urlsplit(self.path)

        if parsed_path.path == "/api/execute":
            self.handle_execute()
        elif parsed_path.path == "/api/chat":
            self.handle_chat()
        elif parsed_path.path == "/api/refresh":
            self.handle_refresh()
        elif parsed_path.path == "/api/tests":
            self.handle_tests_run()
        elif parsed_path.path == "/api/awareness/summary":
            self.handle_awareness_summary()
        elif parsed_path.path == "/api/pai/action":
            self.handle_pai_action()
        elif parsed_path.path == "/api/agent/dispatch":
            self.handle_agent_dispatch()
        elif parsed_path.path == "/api/agent/dispatch/stop":
            self.handle_agent_dispatch_stop()
        elif parsed_path.path == "/api/telemetry/seed":
            self.handle_telemetry_seed()
        elif parsed_path.path == "/api/config" or parsed_path.path.startswith(
            "/api/config/"
        ):
            self.handle_config_save()
        elif _is_api_path(parsed_path.path):
            self._send_api_not_found(parsed_path.path)
        else:
            self.send_error(404, "Endpoint not found")

    def do_GET(self) -> None:
        """Handle GET requests -- dispatch to handler mixins."""
        parsed_path = urlsplit(self.path)

        if parsed_path.path == "/api/status":
            self.handle_status()
        elif parsed_path.path == "/api/health":
            self.handle_health()
        elif parsed_path.path == "/api/config":
            self.handle_config_list()
        elif parsed_path.path.startswith("/api/config/"):
            self.handle_config_get(parsed_path.path)
        elif parsed_path.path == "/api/docs":
            self.handle_docs_list()
        elif parsed_path.path.startswith("/api/docs/"):
            self.handle_docs_get(parsed_path.path)
        elif parsed_path.path == "/api/modules":
            self.handle_modules_list()
        elif parsed_path.path.startswith("/api/modules/"):
            self.handle_module_detail(parsed_path.path)
        elif parsed_path.path == "/api/agents":
            self.handle_agents_list()
        elif parsed_path.path == "/api/scripts":
            self.handle_scripts_list()
        elif parsed_path.path == "/api/pipelines":
            self.handle_pipelines_list()
        elif parsed_path.path == "/api/awareness":
            self.handle_awareness()
        elif parsed_path.path == "/api/llm/config":
            self.handle_llm_config()
        elif parsed_path.path == "/api/agent/dispatch/status":
            self.handle_agent_dispatch_status()
        elif parsed_path.path == "/api/tools":
            self.handle_tools_list()
        elif parsed_path.path == "/api/trust/status":
            self.handle_trust_status()
        elif parsed_path.path == "/api/tests/status":
            self.handle_tests_status()
        elif parsed_path.path == "/api/telemetry":
            self.handle_telemetry()
        elif parsed_path.path == "/api/security/posture":
            self.handle_security_posture()
        elif _is_api_path(parsed_path.path):
            self._send_api_not_found(parsed_path.path)
        else:
            self._serve_static(parsed_path.path, parsed_path.query)

    def do_HEAD(self) -> None:
        """Use the GET routes without writing a response body."""
        self.do_GET()

    def send_json_response(self, data: dict | list, status: int = 200) -> None:
        """Send a JSON response with the given data and HTTP status code."""
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-type", "application/json")
        # Declare the exact body size so real HTTP clients do not have to
        # infer response completion from a server-side socket close.  This is
        # especially important for larger refresh responses under load.
        self.send_header("Content-Length", str(len(body)))
        self._send_cors_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
            self.wfile.flush()

    def log_message(self, format: str, *args) -> None:
        """Override to suppress high-frequency access logs like /api/health."""
        if len(args) > 0 and isinstance(args[0], str):
            req = args[0]
            if "GET /api/health" in req or "GET /api/status" in req:
                return  # Suppress
        super().log_message(format, *args)
