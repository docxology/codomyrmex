"""Offline dashboard launcher tests with isolated loopback listeners."""

import errno
import importlib.util
import json
import socket
import threading
from collections.abc import Generator
from contextlib import ExitStack, closing, contextmanager
from functools import partial
from http.client import HTTPConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from urllib.parse import urlsplit

import pytest
from tests.support.repo_paths import REPO_ROOT

from codomyrmex.website.launch import (
    ADMIN_INDEX_PATH,
    admin_url,
    bind_admin,
    prepare_dashboard,
    wait_for_html,
)

_HOST = "127.0.0.1"


def _load_launcher(name: str, path: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_ADMIN = _load_launcher("admin_dashboard", "scripts/website/launch_dashboard.py")
_PAI = _load_launcher("pai_dashboard", "scripts/pai/dashboard.py")


@contextmanager
def _serving(server: ThreadingHTTPServer) -> Generator[None]:
    worker = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    worker.start()
    try:
        yield
    finally:
        server.shutdown()
        worker.join()


@pytest.mark.parametrize("launcher", [_ADMIN, _PAI], ids=["admin", "pai"])
def test_open_requires_opt_in(launcher: ModuleType) -> None:
    assert not launcher.parse_args([]).open
    assert not launcher.parse_args(["--no-open"]).open
    args = launcher.parse_args(["--open", "--no-setup", "--port=0"])
    assert (args.open, args.no_setup, args.port) == (True, True, 0)


@pytest.mark.parametrize(
    ("launcher", "flags"),
    [
        (_ADMIN, ["--open", "--no-open"]),
        (_PAI, ["--open", "--no-open"]),
        (_ADMIN, ["--port=-1"]),
        (_PAI, ["--port=65536"]),
        (_PAI, ["--port=not-a-port"]),
        (_PAI, ["--pm-port=0"]),
        (_PAI, ["--setup-only", "--no-setup"]),
    ],
)
def test_invalid_launch_options(launcher: ModuleType, flags: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        launcher.parse_args(flags)
    assert exc.value.code == 2


def _write_index(
    root: Path, content: str = "<html><body>Generated Admin</body></html>"
) -> Path:
    index = root / ADMIN_INDEX_PATH.lstrip("/")
    index.parent.mkdir(parents=True)
    index.write_text(content, encoding="utf-8")
    return index


def test_no_setup_requires_generated_index(tmp_path: Path) -> None:
    root_index = tmp_path / "index.html"
    root_index.write_text("<html>Unrelated project page</html>", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="Generated dashboard index not found"):
        prepare_dashboard(tmp_path, generate=False)
    index = _write_index(tmp_path)
    prepare_dashboard(tmp_path, generate=False)
    assert (
        index.read_text(encoding="utf-8") == "<html><body>Generated Admin</body></html>"
    )
    assert (
        root_index.read_text(encoding="utf-8") == "<html>Unrelated project page</html>"
    )


@pytest.mark.parametrize("content", ["", " \n\t "], ids=["empty", "whitespace"])
def test_no_setup_rejects_blank_generated_index(tmp_path: Path, content: str) -> None:
    _write_index(tmp_path, content)
    with pytest.raises(ValueError, match="Generated dashboard index is empty"):
        prepare_dashboard(tmp_path, generate=False)
    with bind_admin(tmp_path, _HOST, 0) as server, _serving(server):
        assert not wait_for_html(admin_url(server), timeout=0.1)


@pytest.mark.parametrize("host", [_HOST, "::1"], ids=["ipv4", "ipv6"])
def test_admin_url_probes_actual_ephemeral_port(tmp_path: Path, host: str) -> None:
    _write_index(tmp_path)
    try:
        server = bind_admin(tmp_path, host, 0)
    except OSError as exc:
        if host == "::1" and exc.errno in {
            errno.EADDRNOTAVAIL,
            errno.EAFNOSUPPORT,
            errno.EPROTONOSUPPORT,
        }:
            pytest.skip("IPv6 loopback unavailable")
        raise
    with server, _serving(server):
        url = admin_url(server)
        endpoint = urlsplit(url)
        assert endpoint.hostname == host
        assert endpoint.port == server.server_port != 0
        assert endpoint.path == "/output/website/index.html"
        assert wait_for_html(url, timeout=1.0)


def test_admin_serves_generated_site_without_exposing_workspace(tmp_path: Path) -> None:
    index = _write_index(tmp_path)
    tools = index.with_name("tools.html")
    tools.write_text("<html>Generated Tools</html>", encoding="utf-8")
    assets = index.parent / "assets"
    assets.mkdir()
    stylesheet = assets / "admin.css"
    stylesheet.write_text("body { color: black; }", encoding="utf-8")
    marker = "Unrelated workspace content"
    (tmp_path / "workspace-only.txt").write_text(marker, encoding="utf-8")
    (tmp_path / "admin-test.toml").write_text("enabled = true\n", encoding="utf-8")

    with (
        bind_admin(tmp_path, _HOST, 0) as server,
        _serving(server),
        closing(HTTPConnection(_HOST, server.server_port, timeout=1.0)) as connection,
    ):
        for alias, page in (("/", index), ("/tools", tools)):
            connection.request("GET", alias)
            with connection.getresponse() as response:
                assert response.status == 302
                location = response.headers["Location"]
                assert location == f"/output/website/{page.name}"

            connection.request("GET", location)
            with connection.getresponse() as response:
                assert response.status == 200
                assert response.read() == page.read_bytes()

        connection.request("GET", "/output/website/assets/admin.css")
        with connection.getresponse() as response:
            assert response.status == 200
            assert response.read() == stylesheet.read_bytes()

        connection.request("GET", "/workspace-only.txt")
        with connection.getresponse() as response:
            assert response.status == 404
            assert marker.encode() not in response.read()

        connection.request("GET", "/api/config")
        with connection.getresponse() as response:
            assert response.status == 200
            assert response.headers.get_content_type() == "application/json"
            configs = json.load(response)
            assert any(config["path"] == "admin-test.toml" for config in configs)


def test_admin_retries_an_occupied_local_port(tmp_path: Path) -> None:
    _write_index(tmp_path)
    with ExitStack() as sockets:
        # Keep an occupied port with room for the adjacent-port fallback.
        while True:
            occupied = sockets.enter_context(socket.socket())
            occupied.bind((_HOST, 0))
            port = occupied.getsockname()[1]
            if port <= 65526:
                break
        occupied.listen()
        with bind_admin(tmp_path, _HOST, port) as server, _serving(server):
            assert server.server_port > port
            assert wait_for_html(admin_url(server), timeout=1.0)


@pytest.mark.parametrize(
    "name",
    ["missing.html", "empty.html", "whitespace.html", "not-html.txt", "redirect"],
)
def test_browser_readiness_requires_nonempty_html_at_target(
    tmp_path: Path, name: str
) -> None:
    index = _write_index(tmp_path)
    (index.parent / "empty.html").write_text("", encoding="utf-8")
    (index.parent / "whitespace.html").write_text(" \n\t ", encoding="utf-8")
    (index.parent / "not-html.txt").write_text(
        "<p>Wrong MIME type</p>", encoding="utf-8"
    )
    redirect = index.parent / "redirect"
    redirect.mkdir()
    (redirect / "index.html").write_text(
        "<html>Redirect target</html>", encoding="utf-8"
    )
    with bind_admin(tmp_path, _HOST, 0) as server, _serving(server):
        url = admin_url(server).rsplit("/", 1)[0]
        assert not wait_for_html(f"{url}/{name}", timeout=0.1)


class _HealthFileHandler(SimpleHTTPRequestHandler):
    extensions_map = {"": "application/json"}


@pytest.mark.parametrize("health", ["ok", "wrong-port", "not-json"])
def test_pm_requires_matching_http_health(tmp_path: Path, health: str) -> None:
    handler = partial(_HealthFileHandler, directory=tmp_path)
    with ThreadingHTTPServer((_HOST, 0), handler) as server:
        port = server.server_port
        api = tmp_path / "api"
        api.mkdir()
        payload = {"status": "ok", "port": port if health == "ok" else port - 1}
        (api / "health").write_text(
            "not JSON" if health == "not-json" else json.dumps(payload),
            encoding="utf-8",
        )
        with _serving(server):
            ready = _PAI._wait_for_pm(
                f"http://{_HOST}:{port}", port, timeout=0.5 if health == "ok" else 0.1
            )
        assert ready is (health == "ok")


def test_tcp_listener_is_not_pm_ready() -> None:
    with socket.socket() as listener:
        listener.bind((_HOST, 0))
        listener.listen()
        port = listener.getsockname()[1]
        assert not _PAI._wait_for_pm(f"http://{_HOST}:{port}", port, timeout=0.1)
