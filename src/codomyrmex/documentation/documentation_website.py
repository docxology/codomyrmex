"""Main entry point and utility functions

This module provides documentation_website functionality including checks for
environment, verifying dependencies, and managing the documentation lifecycle.
"""

import argparse
import glob
import http.client
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from http import HTTPStatus
from ipaddress import ip_address
from urllib.parse import urlsplit

from codomyrmex.logging_monitoring import get_logger, setup_logging

# Importing this module must not configure logging: handlers belong to the
# application. main() configures logging for the command-line entry point.
logger = get_logger(__name__)

# SCRIPT_DIR is the directory containing this module
# (e.g., .../codomyrmex/src/codomyrmex/documentation/).
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# CODOMYRMEX_SRC_DIR is the directory that holds the 'codomyrmex' package
# (e.g., .../codomyrmex/src/).
CODOMYRMEX_SRC_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))

# Script's directory is 'documentation/'
DOCUSAURUS_ROOT_DIR = SCRIPT_DIR  # This script is inside the Docusaurus root


def _docs_authority(host: str, port: int) -> str:
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


DEFAULT_DOCS_PORT = int(os.getenv("DOCS_PORT", "3000"))
DOCUSAURUS_BASE_PATH = "/codomyrmex/"
_DOCS_HOST = os.getenv("DOCS_HOST", "localhost").removeprefix("[").removesuffix("]")
_url_host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(_DOCS_HOST, _DOCS_HOST)
EFFECTIVE_DOCS_URL = (
    f"http://{_docs_authority(_url_host, DEFAULT_DOCS_PORT)}{DOCUSAURUS_BASE_PATH}"
)

DEFAULT_ACTION = "full_cycle"
_READINESS_TIMEOUT = 10.0
_READINESS_PREFIX_BYTES = 4096
_SERVER_TIMEOUT = 300.0
_CAN_OBSERVE_UNREAPED_EXIT = all(
    hasattr(os, name) for name in ("waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT")
)
_LocalDocsTarget = tuple[tuple[str, ...], int, str]


def command_exists(command):
    """Check if a command exists on PATH."""
    return shutil.which(command) is not None


def check_doc_environment():
    """Checks for Node.js and npm/yarn."""
    logger.info("Checking documentation development environment...")
    node_ok = command_exists("node")
    npm_ok = command_exists("npm")
    yarn_ok = command_exists("yarn")

    if not node_ok:
        logger.error("Node.js not found. Please install Node.js (v18+ recommended).")
        logger.error("See: https://nodejs.org/")
        return False
    logger.info("Node.js found.")

    if not (npm_ok or yarn_ok):
        logger.error(
            "Neither npm nor yarn found. Please install npm (comes with Node.js) or yarn."
        )
        logger.error("npm: https://www.npmjs.com/get-npm")
        logger.error("Yarn: https://classic.yarnpkg.com/en/docs/install")
        return False

    if npm_ok:
        logger.info("npm found.")
    else:
        logger.warning(
            "npm not found. Some operations might require it if yarn is not preferred/available."
        )

    if yarn_ok:
        logger.info("Yarn found.")
    else:
        logger.warning("Yarn not found. Operations will default to npm if available.")

    logger.info(
        "Basic documentation environment check passed (Node.js and at least one package manager)."
    )
    return True


def run_command_stream_output(command_parts, cwd, timeout: float = 300.0):
    """
    Helper to run a command and log its output.

    ``readline()`` cannot be bounded by a later ``wait(timeout=...)`` call:
    commands that keep stdout open can block forever before ``wait`` runs.
    ``communicate(timeout=...)`` applies the deadline to both output capture
    and process completion, then terminates the child on timeout.

    Returns True if successful, False otherwise.
    """
    process = None
    try:
        logger.info("Running command: %s in %s", " ".join(command_parts), cwd)
        process = subprocess.Popen(
            command_parts,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        output, _ = process.communicate(timeout=timeout)
        for line in output.splitlines():
            logger.info(line.strip())

        if process.returncode == 0:
            logger.info("Command '%s' executed successfully.", " ".join(command_parts))
            return True
        logger.error(
            "Command '%s' failed with return code %s.",
            " ".join(command_parts),
            process.returncode,
        )
        return False
    except subprocess.TimeoutExpired:
        if process is not None:
            process.kill()
            output, _ = process.communicate()
            for line in output.splitlines():
                logger.info(line.strip())
        logger.error(
            "Command '%s' timed out after %.1f seconds.",
            " ".join(command_parts),
            timeout,
        )
        return False
    except FileNotFoundError:
        logger.error(
            "Error: Command '%s' not found. Is it installed and in PATH?",
            command_parts[0],
        )
        return False
    except Exception as e:
        logger.error(
            "An error occurred while running '%s': %s",
            " ".join(command_parts),
            e,
        )
        return False


def install_dependencies(package_manager="npm", cwd=None):
    """Install documentation dependencies in an explicit working directory.

    ``cwd`` is primarily useful for isolated validation and callers that keep
    more than one documentation checkout.  The default remains the bundled
    Docusaurus directory for the CLI path.
    """
    logger.info("Attempting to install dependencies using %s...", package_manager)
    if package_manager == "yarn" and command_exists("yarn"):
        cmd = ["yarn", "install"]
    elif command_exists("npm"):
        cmd = ["npm", "install"]
        if package_manager == "yarn":
            logger.warning("Yarn specified but not found, falling back to npm.")
    else:
        logger.error("Neither npm nor yarn found. Cannot install dependencies.")
        return False

    working_dir = os.fspath(cwd) if cwd is not None else DOCUSAURUS_ROOT_DIR
    return run_command_stream_output(cmd, working_dir)


def _local_docs_target(url: str) -> _LocalDocsTarget | None:
    parsed = urlsplit(url)
    host, port = parsed.hostname, parsed.port
    if parsed.scheme != "http" or host is None or port is None:
        return None
    if host == "localhost":
        # Do not send the readiness probe through a proxy or DNS.
        return ("127.0.0.1", "::1"), port, parsed.path
    try:
        if ip_address(host).is_loopback:
            return (host,), port, parsed.path
    except ValueError:
        pass  # A hostname other than localhost is not a loopback literal.
    return None


def _has_nonblank_prefix(response: http.client.HTTPResponse) -> bool:
    remaining = _READINESS_PREFIX_BYTES
    while remaining:
        # Inspect available bytes without waiting for the whole prefix to arrive.
        chunk = response.read1(remaining)
        if not chunk:
            return False
        if not chunk.isspace():
            return True
        remaining -= len(chunk)
    return False


def _wait_for_docs_page(
    target: _LocalDocsTarget,
    server_exited: Callable[[], bool] | None = None,
    *,
    timeout: float = _READINESS_TIMEOUT,
) -> str | None:
    if server_exited is not None and server_exited():
        return None

    hosts, port, path = target
    ready = threading.Event()
    stop = threading.Event()
    active_socket: socket.socket | None = None
    ready_url: str | None = None

    def probe():
        nonlocal active_socket, ready_url
        while not stop.is_set():
            for host in hosts:
                connection = http.client.HTTPConnection(host, port, timeout=0.25)
                try:
                    connection.connect()
                    active_socket = connection.sock
                    if stop.is_set():
                        return
                    # HTTPConnection sends the numeric Host the browser will use.
                    connection.request("GET", path)
                    with connection.getresponse() as response:
                        if (
                            response.status == HTTPStatus.OK
                            and response.headers.get_content_type() == "text/html"
                            and _has_nonblank_prefix(response)
                        ):
                            ready_url = f"http://{_docs_authority(host, port)}{path}"
                            ready.set()
                            return
                except (OSError, http.client.HTTPException):
                    pass  # The listener may not be up or serving HTTP yet.
                finally:
                    connection.close()
                    active_socket = None
                if stop.is_set():
                    return
            stop.wait(0.1)

    deadline = time.monotonic() + timeout
    # The caller's deadline also applies if a server trickles response bytes:
    # a socket timeout alone only bounds individual reads.
    threading.Thread(target=probe, daemon=True).start()
    try:
        while (remaining := deadline - time.monotonic()) > 0:
            if server_exited is not None and server_exited():
                break
            if ready.wait(min(remaining, 0.1)):
                if time.monotonic() < deadline and (
                    server_exited is None or not server_exited()
                ):
                    return ready_url
                break
        return None
    finally:
        stop.set()
        sock = active_socket
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # The probe already closed its connection.


def _open_docs_page(
    target: _LocalDocsTarget | None,
    server_exited: Callable[[], bool] | None = None,
    stopping: threading.Event | None = None,
) -> None:
    if target is None:
        logger.warning(
            "Browser opening requires a loopback URL: %s", EFFECTIVE_DOCS_URL
        )
        return
    if (url := _wait_for_docs_page(target, server_exited)) is None:
        logger.warning(
            "Documentation page did not become ready at %s.", EFFECTIVE_DOCS_URL
        )
        return

    def open_browser() -> None:
        try:
            # Select one controller. A failed explicit BROWSER must not fall
            # through to a different browser (or a different user session).
            browser = webbrowser.get()
            if stopping is not None and stopping.is_set():
                return
            if not browser.open(url):
                logger.warning("Could not open a browser. Open %s manually.", url)
        except (OSError, webbrowser.Error) as error:
            logger.warning("Could not open %s: %s", url, error)

    if stopping is None:
        open_browser()
    else:
        # A foreground BROWSER command can outlive the docs server.
        threading.Thread(target=open_browser, daemon=True).start()


def _has_listener(target: _LocalDocsTarget) -> bool:
    hosts, port, _ = target
    for host in hosts:
        try:
            with socket.create_connection((host, port), timeout=0.25):
                return True
        except OSError:
            continue
    return False


def _group_leader_exited(pid: int) -> bool:
    # Do not release the session leader's PID while it identifies our group.
    flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
    return os.waitid(os.P_PID, pid, flags) is not None


def _stop_docs_server(process: subprocess.Popen[bytes], *, owns_group: bool) -> None:
    if owns_group:
        try:
            # Without waitid, do not reap the leader until both signals are sent.
            if not _CAN_OBSERVE_UNREAPED_EXIT or not _group_leader_exited(process.pid):
                os.killpg(process.pid, signal.SIGTERM)
                time.sleep(1)
                if _CAN_OBSERVE_UNREAPED_EXIT:
                    _group_leader_exited(process.pid)  # The leader must still be ours.
            # An exited wrapper only needs its leftover group members stopped.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except PermissionError:
                # Darwin can report EPERM when TERM left only an unreaped
                # leader. Poll only after the last group signal: it can free
                # the group ID. Never mask a denial for a live wrapper.
                if sys.platform != "darwin" or process.poll() is None:
                    raise
                logger.warning(
                    "Preview wrapper exited; macOS denied final group escalation."
                )
        except (ChildProcessError, ProcessLookupError):
            pass
        process.wait()
        return

    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _run_docs_server(
    cmd: list[str],
    cwd,
    *,
    open_browser: bool,
    timeout: float = _SERVER_TIMEOUT,
) -> bool:
    process = None
    stopping = None
    pending_signal: int | None = None
    saved_handlers = {}

    def request_shutdown(signum, _frame):
        nonlocal pending_signal
        # A terminating signal takes precedence over Ctrl+C.
        if pending_signal is None or pending_signal == signal.SIGINT:
            pending_signal = signum

    def check_cancellation() -> None:
        if pending_signal == signal.SIGINT:
            raise KeyboardInterrupt
        if pending_signal is not None:
            raise SystemExit(128 + pending_signal)

    # Keep the caller's group if we cannot relay termination or cannot keep
    # the child unreaped ourselves. An ignored or handled SIGCHLD can reap it.
    owns_group = (
        os.name == "posix"
        and threading.current_thread() is threading.main_thread()
        and signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
        and signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL
    )
    try:
        if owns_group:
            for signum, default in (
                (signal.SIGTERM, signal.SIG_DFL),
                (signal.SIGHUP, signal.SIG_DFL),
                (signal.SIGQUIT, signal.SIG_DFL),
                (signal.SIGINT, signal.default_int_handler),
            ):
                if signal.getsignal(signum) == default:
                    signal.signal(signum, request_shutdown)
                    saved_handlers[signum] = default
        target = _local_docs_target(EFFECTIVE_DOCS_URL) if open_browser else None
        if target is not None and _has_listener(target):
            logger.warning(
                "A listener already owns %s; not opening a browser for this launch.",
                EFFECTIVE_DOCS_URL,
            )
            open_browser = False

        logger.info("Running command: %s in %s", " ".join(cmd), cwd)
        logger.info("Documentation URL: %s (stop with Ctrl+C).", EFFECTIVE_DOCS_URL)
        check_cancellation()
        try:
            process = subprocess.Popen(cmd, cwd=cwd, start_new_session=owns_group)
        except OSError as error:
            logger.error("Could not start '%s': %s", cmd[0], error)
            return False

        def server_exited() -> bool:
            check_cancellation()
            if owns_group and _CAN_OBSERVE_UNREAPED_EXIT:
                exited = _group_leader_exited(process.pid)
            else:
                exited = process.poll() is not None
            check_cancellation()
            return exited

        deadline = time.monotonic() + timeout
        if open_browser:
            stopping = threading.Event()
            _open_docs_page(target, server_exited, stopping)
        if owns_group:
            while not server_exited():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                time.sleep(min(remaining, 0.05))
        else:
            process.wait(timeout=max(0.0, deadline - time.monotonic()))
    except KeyboardInterrupt:
        logger.info("Documentation server stopped by user (Ctrl+C).")
        return True
    except subprocess.TimeoutExpired:
        logger.error("Documentation server timed out after %.1f seconds.", timeout)
        return False
    finally:
        try:
            if stopping is not None:
                stopping.set()
            # poll may already have reaped the leader and released its group ID.
            if process is not None and process.returncode is None:
                _stop_docs_server(process, owns_group=owns_group)
        finally:
            for signum, handler in saved_handlers.items():
                signal.signal(signum, handler)
        if pending_signal is not None and pending_signal != signal.SIGINT:
            signal.raise_signal(pending_signal)

    if process.returncode != 0:
        logger.error("Documentation server exited with code %d.", process.returncode)
        return False
    return True


def _server_address_args() -> list[str]:
    return ["--host", _DOCS_HOST, "--port", str(DEFAULT_DOCS_PORT)]


def start_dev_server(package_manager="npm", *, open_browser: bool = False):
    """Run the Docusaurus development server until it stops."""
    if package_manager == "yarn" and command_exists("yarn"):
        cmd = ["yarn", "start"]
    elif command_exists("npm"):
        cmd = ["npm", "run", "start", "--"]
        if package_manager == "yarn":
            logger.warning("Yarn specified but not found, falling back to npm.")
    else:
        logger.error("Neither npm nor yarn found. Cannot start server.")
        return False

    return _run_docs_server(
        [*cmd, *_server_address_args()], DOCUSAURUS_ROOT_DIR, open_browser=open_browser
    )


def build_static_site(package_manager="npm", docs_root=None):
    """Build the static Docusaurus site.

    ``docs_root`` is an optional explicit working directory for isolated
    validation and alternate documentation checkouts.  The package-local
    Docusaurus root remains the default CLI behavior.
    """
    logger.info("Attempting to build static site using %s...", package_manager)
    if package_manager == "yarn" and command_exists("yarn"):
        cmd = ["yarn", "build"]
    elif command_exists("npm"):
        cmd = ["npm", "run", "build"]
        if package_manager == "yarn":
            logger.warning("Yarn specified but not found, falling back to npm.")
    else:
        logger.error("Neither npm nor yarn found. Cannot build site.")
        return False

    working_dir = os.fspath(docs_root) if docs_root is not None else DOCUSAURUS_ROOT_DIR
    success = run_command_stream_output(cmd, working_dir)
    if success:
        logger.info(
            "Static site built successfully in '%s'",
            os.path.join(working_dir, "build"),
        )
    return success


def serve_static_site(
    package_manager="npm", docs_root=None, *, open_browser: bool = False
):
    """Serve a previously built static Docusaurus site.

    ``docs_root`` is an optional explicit working directory for isolated
    validation and alternate documentation checkouts.  The package-local
    Docusaurus root remains the default CLI behavior.
    """
    working_dir = os.fspath(docs_root) if docs_root is not None else DOCUSAURUS_ROOT_DIR
    build_dir = os.path.join(working_dir, "build")
    if not os.path.exists(build_dir) or not os.listdir(build_dir):
        logger.error(
            "Build directory '%s' does not exist or is empty. Please build the site first using the 'build' action.",
            build_dir,
        )
        return False

    if package_manager == "yarn" and command_exists("yarn"):
        cmd = ["yarn", "docusaurus", "serve"]
    elif command_exists("npm"):
        cmd = ["npm", "exec", "--", "docusaurus", "serve"]
        if package_manager == "yarn":
            logger.warning("Yarn specified but not found, falling back to npm.")
    else:
        logger.error("Neither npm nor yarn found. Cannot serve site.")
        return False

    return _run_docs_server(
        [*cmd, "--no-open", *_server_address_args()],
        working_dir,
        open_browser=open_browser,
    )


def print_assessment_checklist():
    """Prints a checklist for manually assessing the documentation website."""
    print("\n--- Documentation Website Assessment Checklist ---")
    checklist = [
        "Overall Navigation: Check main navbar and sidebar. Are all modules present and clickable?",
        "Content Rendering: Verify Markdown rendering (headings, lists, code blocks, tables).",
        "Content Accuracy: Read through content. Is it up-to-date and correct?",
        "Internal Links: Test all internal links within pages and between pages/modules.",
        "External Links: Verify any external links lead to correct destinations.",
        "Code Blocks: Ensure code examples are correctly formatted and highlighted.",
        "Look and Feel: Check overall appearance. Is it responsive on different screen sizes?",
        "Console Errors: Open browser developer tools (F12) and check for JavaScript console errors.",
    ]
    for item in checklist:
        print(f"- [ ] {item}")
    print("--- End of Checklist ---", flush=True)


def aggregate_docs(source_root: str | None = None, dest_root: str | None = None):
    """Aggregate module documentation into the Docusaurus docs/modules folder.

    This copies canonical documentation files from each src/codomyrmex/<module>/ directory into
    the destination docs/modules/<module>/ folder so the documentation site can present a unified
    view. The project-root docs/modules/ directory is the canonical location for documentation
    output; the obsolete documentation/docs/modules/ path has been removed.

    By default, it scans the project `src/codomyrmex/` directory and copies recognized
    documentation files and the `docs/` subfolder contents.
    """
    logger.info("Starting documentation aggregation process...")

    project_root = os.path.abspath(os.path.join(DOCUSAURUS_ROOT_DIR, "..", "..", ".."))
    source_root = source_root or os.path.join(project_root, "src", "codomyrmex")
    dest_root = dest_root or os.path.join(project_root, "docs", "modules")

    logger.info("Source docs root: %s", source_root)
    logger.info("Destination docs root: %s", dest_root)

    # Recognized top-level module doc filenames to copy
    top_level_files = [
        "README.md",
        "API_SPECIFICATION.md",
        "MCP_TOOL_SPECIFICATION.md",
        "USAGE_EXAMPLES.md",
        "CHANGELOG.md",
        "SECURITY.md",
    ]

    module_paths = [
        path
        for path in sorted(glob.glob(os.path.join(source_root, "*")))
        if os.path.isdir(path) and os.path.basename(path) != "documentation"
    ]
    # Validate the complete copy plan before any filesystem mutation. Reused
    # legacy destinations must be migrated explicitly, preserving both blobs.
    for module_path in module_paths:
        module_name = os.path.basename(module_path)
        if os.path.isdir(dest_root):
            variants = [
                name
                for name in os.listdir(dest_root)
                if name.casefold() == module_name.casefold()
            ]
            if any(name != module_name for name in variants):
                raise FileExistsError(
                    "Documentation destination has a module casing collision"
                )
        dest_module_dir = os.path.join(dest_root, module_name)
        if not os.path.isdir(dest_module_dir):
            continue
        names = os.listdir(dest_module_dir)
        for filename in top_level_files:
            if not os.path.isfile(os.path.join(module_path, filename)):
                continue
            variants = [
                name for name in names if name.casefold() == filename.casefold()
            ]
            if any(name != filename for name in variants):
                raise FileExistsError(
                    "Documentation destination has a filename casing collision"
                )
    os.makedirs(dest_root, exist_ok=True)

    for module_path in module_paths:
        if not os.path.isdir(module_path):
            continue
        module_name = os.path.basename(module_path)

        # Skip the documentation module to avoid recursive copying
        if module_name == "documentation":
            continue

        dest_module_dir = os.path.join(dest_root, module_name)
        # Create destination module dir
        os.makedirs(dest_module_dir, exist_ok=True)

        # Copy top-level recognized files
        for fname in top_level_files:
            src = os.path.join(module_path, fname)
            if os.path.exists(src):
                try:
                    # Preserve canonical casing on macOS, Windows and Linux.
                    dest_fname = fname
                    dest_path = os.path.join(dest_module_dir, dest_fname)
                    shutil.copy2(src, dest_path)
                    logger.info("Copied %s -> %s", src, dest_path)
                except Exception as e:
                    logger.error("Failed to copy %s -> %s: %s", src, dest_module_dir, e)

        # Copy module docs/ subtree if present
        src_docs_dir = os.path.join(module_path, "docs")
        if os.path.exists(src_docs_dir) and os.path.isdir(src_docs_dir):
            # Destination docs subfolder
            dest_docs_subdir = os.path.join(dest_module_dir, "docs")
            # Remove existing dest subtree to avoid stale files
            if os.path.exists(dest_docs_subdir):
                try:
                    shutil.rmtree(dest_docs_subdir)
                except Exception as e:
                    logger.warning(
                        "Could not remove existing docs at %s: %s", dest_docs_subdir, e
                    )
            try:
                shutil.copytree(src_docs_dir, dest_docs_subdir)
                logger.info("Copied docs tree %s -> %s", src_docs_dir, dest_docs_subdir)
            except Exception as e:
                logger.error(
                    "Failed to copy docs tree %s -> %s: %s",
                    src_docs_dir,
                    dest_docs_subdir,
                    e,
                )

    logger.info(
        "Documentation aggregation complete. Please review 'docs/modules/' (project root) for results."
    )


def validate_doc_versions():
    """Validate version consistency between source and aggregated documentation."""
    logger.info("Starting documentation version validation...")

    project_root = os.path.abspath(os.path.join(DOCUSAURUS_ROOT_DIR, "..", "..", ".."))
    source_root = os.path.join(project_root, "src", "codomyrmex")
    dest_root = os.path.join(project_root, "docs", "modules")

    validation_errors = []
    validation_warnings = []

    for module_path in sorted(glob.glob(os.path.join(source_root, "*"))):
        if not os.path.isdir(module_path):
            continue
        module_name = os.path.basename(module_path)
        dest_module_dir = os.path.join(dest_root, module_name)

        # Check if aggregated docs exist
        if not os.path.exists(dest_module_dir):
            validation_warnings.append(
                f"Module {module_name}: No aggregated documentation found"
            )
            continue

        # Compare CHANGELOG.md versions
        src_changelog = os.path.join(module_path, "CHANGELOG.md")
        dest_changelog = os.path.join(dest_module_dir, "CHANGELOG.md")

        if os.path.exists(src_changelog) and os.path.exists(dest_changelog):
            try:
                with open(src_changelog) as f:
                    src_content = f.read()
                with open(dest_changelog) as f:
                    dest_content = f.read()

                if src_content != dest_content:
                    validation_errors.append(
                        f"Module {module_name}: CHANGELOG.md differs between source and aggregated docs"
                    )
            except Exception as e:
                validation_errors.append(
                    f"Module {module_name}: Error comparing CHANGELOG.md: {e}"
                )

        # Check file modification times
        for fname in ["README.md", "API_SPECIFICATION.md", "MCP_TOOL_SPECIFICATION.md"]:
            src_file = os.path.join(module_path, fname)
            dest_file = os.path.join(dest_module_dir, fname)

            if os.path.exists(src_file) and os.path.exists(dest_file):
                src_mtime = os.path.getmtime(src_file)
                dest_mtime = os.path.getmtime(dest_file)

                if src_mtime > dest_mtime:
                    validation_warnings.append(
                        f"Module {module_name}: {fname} is newer in source than aggregated docs"
                    )

    if validation_errors:
        logger.error("Version validation found errors:")
        for error in validation_errors:
            logger.error("  - %s", error)
    else:
        logger.info("No version validation errors found")

    if validation_warnings:
        logger.warning("Version validation found warnings:")
        for warning in validation_warnings:
            logger.warning("  - %s", warning)
    else:
        logger.info("No version validation warnings found")

    return len(validation_errors) == 0, validation_errors, validation_warnings


def assess_site(*, open_browser: bool = False):
    """Print the local URL and manual checklist; optionally open a ready page."""
    print(f"Documentation URL: {EFFECTIVE_DOCS_URL}")
    print_assessment_checklist()
    if open_browser:
        _open_docs_page(_local_docs_target(EFFECTIVE_DOCS_URL))


def main():
    """Main."""
    setup_logging()

    parser = argparse.ArgumentParser(
        description=(
            "Manage and assess the Codomyrmex documentation website. "
            "This script should be run from the 'documentation' directory, "
            "or ensure 'codomyrmex' project root is in PYTHONPATH for full logging features. "
            f"If no action is specified, it defaults to '{DEFAULT_ACTION}'."
        ),
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "action",
        nargs="?",
        default=DEFAULT_ACTION,
        choices=[
            "checkenv",
            "install",
            "start",
            "build",
            "serve",
            "assess",
            "aggregate_docs",
            "validate_docs",
            DEFAULT_ACTION,
        ],
        help=(
            "Action to perform:\n"
            "'checkenv'   Check Node.js/npm/yarn.\n"
            "'install'    Install Docusaurus dependencies.\n"
            "'start'      Run the Docusaurus development server (hot-reloading).\n"
            "'build'      Build the static Docusaurus site to the 'build/' directory.\n"
            "'serve'      Serve the statically built site from 'build/'.\n"
            "'assess'     Print the local URL and assessment checklist.\n"
            "'aggregate_docs' Aggregate module documentation into 'docs/modules'.\n"
            "'validate_docs' Validate version consistency between source and aggregated docs.\n"
            f"'{DEFAULT_ACTION}' (Default) Perform: checkenv -> install -> build -> serve with checklist."
        ),
    )
    parser.add_argument(
        "--pm",
        choices=["npm", "yarn"],
        default="npm",
        help="Package manager to use (npm or yarn). Default: npm.",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open a browser only once the local page is ready (start, serve, assess, full_cycle).",
    )
    parser.add_argument(
        "--source-root",
        default=None,
        help="aggregate_docs: module source root (default: src/codomyrmex).",
    )
    parser.add_argument(
        "--dest-root",
        default=None,
        help="aggregate_docs: destination for aggregated docs (default: the site's docs/modules).",
    )

    args = parser.parse_args()

    action_to_perform = args.action
    if args.open and action_to_perform not in {
        "start",
        "serve",
        "assess",
        DEFAULT_ACTION,
    }:
        parser.error("--open requires start, serve, assess, or full_cycle")

    if action_to_perform == "checkenv":
        check_doc_environment()
    elif action_to_perform == "install":
        if check_doc_environment():
            install_dependencies(args.pm)
    elif action_to_perform == "start":
        if not check_doc_environment() or not start_dev_server(
            args.pm, open_browser=args.open
        ):
            sys.exit(1)
    elif action_to_perform == "build":
        if check_doc_environment():
            install_dependencies(args.pm)  # Ensure deps are there before build
            build_static_site(args.pm)
    elif action_to_perform == "serve":
        assess_site()
        if not serve_static_site(args.pm, open_browser=args.open):
            sys.exit(1)
    elif action_to_perform == "assess":
        assess_site(open_browser=args.open)
    elif action_to_perform == "aggregate_docs":
        aggregate_docs(source_root=args.source_root, dest_root=args.dest_root)
    elif action_to_perform == "validate_docs":
        is_valid, _errors, _warnings = validate_doc_versions()
        if not is_valid:
            logger.error("Documentation validation failed!")
            sys.exit(1)
    elif action_to_perform == DEFAULT_ACTION:
        logger.info("--- Starting '%s' sequence ---", DEFAULT_ACTION)
        if not check_doc_environment():
            logger.error("Environment check failed. Aborting '%s'.", DEFAULT_ACTION)
            sys.exit(1)

        logger.info("--- Step 1 (%s): Installing dependencies ---", DEFAULT_ACTION)
        if not install_dependencies(args.pm):
            logger.error(
                "Dependency installation failed. Aborting '%s'.", DEFAULT_ACTION
            )
            sys.exit(1)

        logger.info("--- Step 2 (%s): Building static site ---", DEFAULT_ACTION)
        if not build_static_site(args.pm):
            logger.error("Static site build failed. Aborting '%s'.", DEFAULT_ACTION)
            sys.exit(1)

        logger.info("--- Step 3 (%s): Serving site ---", DEFAULT_ACTION)
        assess_site()
        if not serve_static_site(args.pm, open_browser=args.open):
            sys.exit(1)


if __name__ == "__main__":
    main()
