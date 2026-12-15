"""Shared setup, binding, and HTTP readiness for the Admin launchers."""

import argparse
import errno
import http.client
import os
import socket
import stat
import threading
import time
import webbrowser
from collections.abc import Callable
from contextlib import closing, suppress
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from codomyrmex.utils.cli_helpers import print_error, print_info, print_warning

from .data_provider import DataProvider
from .generator import WebsiteGenerator
from .server import WebsiteServer, _resolve_within

DEFAULT_ADMIN_HOST = "127.0.0.1"
DEFAULT_ADMIN_PORT = 8787
ADMIN_INDEX_PATH = "/output/website/index.html"
_MAX_BIND_ATTEMPTS = 10
_ADMIN_READY_TIMEOUT = 5.0
_PORT_IN_USE = {errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE)}


class _AdminHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False


class _AdminIPv6HTTPServer(_AdminHTTPServer):
    address_family = socket.AF_INET6


def is_port_in_use(error: OSError) -> bool:
    """Identify address-in-use errors on POSIX and Winsock."""
    return (
        error.errno in _PORT_IN_USE or getattr(error, "winerror", None) in _PORT_IN_USE
    )


def parse_port(value: str, *, minimum: int = 0) -> int:
    """Parse a TCP port; zero requests an ephemeral port where supported."""
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not minimum <= port <= 65535:
        raise argparse.ArgumentTypeError(f"port must be between {minimum} and 65535")
    return port


def add_admin_arguments(parser: argparse.ArgumentParser) -> None:
    """Use the same binding and browser options in both launchers."""
    parser.add_argument(
        "--port",
        type=parse_port,
        default=DEFAULT_ADMIN_PORT,
        help=f"Admin port (default: {DEFAULT_ADMIN_PORT}; 0 selects an available port)",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_ADMIN_HOST,
        help=f"Admin bind host (default: {DEFAULT_ADMIN_HOST})",
    )
    browser = parser.add_mutually_exclusive_group()
    browser.add_argument(
        "--open", action="store_true", help="Open Admin once it serves HTML"
    )
    browser.add_argument(
        "--no-open",
        dest="open",
        action="store_false",
        help="Do not open a browser (default)",
    )
    parser.set_defaults(open=False)


def prepare_dashboard(project_root: Path, *, generate: bool) -> None:
    """Generate or reuse a nonblank index within the canonical dashboard mount."""
    project_root = project_root.resolve()
    index = project_root / ADMIN_INDEX_PATH.lstrip("/")
    site_dir = index.parent
    for directory in (site_dir.parent, site_dir):
        if directory.is_symlink():
            raise ValueError(f"Dashboard output cannot be a symlink: {directory}")
    if _resolve_within(index, site_dir) is None:
        raise ValueError(f"Dashboard index must resolve within {site_dir}: {index}")
    if generate:
        WebsiteGenerator(
            output_dir=str(site_dir), root_dir=str(project_root)
        ).generate()

    hint = "Run without --no-setup to regenerate it."
    try:
        info = index.stat()
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Generated dashboard index not found: {index}. {hint}"
        ) from exc
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Generated dashboard index is not a file: {index}. {hint}")
    if info.st_size:
        with index.open("rb") as stream:
            while chunk := stream.read(4096):
                if not chunk.isspace():
                    return
    raise ValueError(f"Generated dashboard index is empty: {index}. {hint}")


def bind_admin(project_root: Path, host: str, port: int) -> ThreadingHTTPServer:
    """Bind Admin, retrying nearby ports only when the requested port is busy."""
    provider = DataProvider(root_dir=project_root, start_push=False)

    class AdminHandler(WebsiteServer):
        root_dir = project_root
        data_provider = provider

    server_type = _AdminIPv6HTTPServer if ":" in host else _AdminHTTPServer
    last_port = min(port + _MAX_BIND_ATTEMPTS - 1, 65535) if port else 0
    for candidate in range(port, last_port):
        try:
            return server_type((host, candidate), AdminHandler)
        except OSError as exc:
            if not is_port_in_use(exc):
                raise
            print_info(f"Admin port {candidate} is busy; trying {candidate + 1}.")
    return server_type((host, last_port), AdminHandler)


def admin_url(server: ThreadingHTTPServer) -> str:
    """Return the canonical browser URL using the actual bound address."""
    host, port = cast("tuple[str, int]", server.server_address[:2])
    if host == "0.0.0.0":
        host = DEFAULT_ADMIN_HOST
    if host == "::":
        host = "::1"
    if ":" in host:
        host = f"[{host}]"
    return f"http://{host}:{port}{ADMIN_INDEX_PATH}"


def _interrupt_read(sock: socket.socket) -> None:
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


def _probe_http(
    authority: str,
    path: str,
    media_type: str,
    accepts: Callable[[bytes], bool],
    timeout: float,
) -> bool:
    deadline = time.monotonic() + timeout
    with closing(http.client.HTTPConnection(authority, timeout=timeout)) as connection:
        connection.connect()
        # A socket timeout only bounds inactivity, not a slowly streaming reply.
        timer = threading.Timer(
            max(0.0, deadline - time.monotonic()),
            _interrupt_read,
            args=(cast("socket.socket", connection.sock),),
        )
        timer.daemon = True
        timer.start()
        try:
            connection.request("GET", path)
            with connection.getresponse() as response:
                return (
                    response.status == 200
                    and response.headers.get_content_type() == media_type
                    and accepts(response.read(4096))
                )
        finally:
            timer.cancel()


def wait_for_http(
    url: str,
    *,
    media_type: str,
    accepts: Callable[[bytes], bool],
    timeout: float,
    is_running: Callable[[], bool] | None = None,
) -> bool:
    """Wait for a direct HTTP 200 with the expected media type and body prefix."""
    endpoint = urlsplit(url)
    path = endpoint.path or "/"
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        if is_running is not None and not is_running():
            return False
        try:
            ready = _probe_http(
                endpoint.netloc, path, media_type, accepts, min(0.5, remaining)
            )
        except (OSError, http.client.HTTPException):
            ready = False
        if ready:
            return time.monotonic() < deadline and (is_running is None or is_running())
        if (remaining := deadline - time.monotonic()) > 0:
            time.sleep(min(0.1, remaining))
    return False


def wait_for_html(url: str, *, timeout: float = _ADMIN_READY_TIMEOUT) -> bool:
    """Require a successful, nonempty HTML GET, without following redirects."""
    return wait_for_http(
        url,
        media_type="text/html",
        accepts=lambda body: bool(body.strip()),
        timeout=timeout,
    )


def serve_admin(server: ThreadingHTTPServer, *, open_browser: bool) -> int:
    """Serve Admin until interrupted; only an explicit request opens its URL."""
    url = admin_url(server)
    print(f"Codomyrmex Admin: {url}", flush=True)
    print_info("Press Ctrl+C to stop.")
    if not open_browser:
        server.serve_forever()
        return 0

    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        if not wait_for_html(url):
            print_error(
                f"Admin did not serve nonempty HTML at {url} "
                f"within {_ADMIN_READY_TIMEOUT:g} seconds; browser not opened."
            )
            return 1
        try:
            opened = webbrowser.open(url, new=2)
        except (OSError, webbrowser.Error) as exc:
            print_warning(f"Could not open a browser: {exc}. Open {url} manually.")
        else:
            if not opened:
                print_warning(f"Could not open a browser. Open {url} manually.")
        worker.join()
    finally:
        server.shutdown()
        worker.join()
    return 0
