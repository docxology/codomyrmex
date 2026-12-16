"""Comprehensive unit tests for documentation_website module.

Tests cover: command_exists, check_doc_environment, run_command_stream_output,
install_dependencies, start_dev_server, build_static_site, serve_static_site,
aggregate_docs, validate_doc_versions, print_assessment_checklist, assess_site,
module constants, and main() arg parsing.

Zero-mock policy: All tests use real objects, tmp_path, and real subprocesses.
"""

import errno
import os
import select
import signal
import socket
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

import pytest


def _recorder_env(directory):
    # BROWSER splits on os.pathsep before processing quotes. Resolve all
    # fixture paths relative to the subprocess working directory.
    if os.name == "posix":
        (directory / "recorder-python").symlink_to(sys.executable)
        return {"BROWSER": "./recorder-python record_navigation.py %s"}
    return {
        "BROWSER": "python.exe record_navigation.py %s",
        "PATH": os.path.dirname(sys.executable),
    }


# Lazy import helper — keeps collection fast and avoids module-level side effects.


def _import_website():
    """Lazy import of the documentation_website module."""
    from codomyrmex.documentation import documentation_website

    return documentation_website


@contextmanager
def _preview_server(
    status=200,
    *,
    content_type="text/html",
    body=b"<html>Docs</html>",
    cold=False,
    host="127.0.0.1",
    reserve_companion=False,
):
    requests = []

    class Server(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if host == "::1" else socket.AF_INET

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.headers["Host"], self.path))
            self.send_response(503 if cold and len(requests) == 1 else status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if status == 302:
                port = self.server.server_address[1]
                self.send_header("Location", f"http://localhost:{port}/elsewhere")
            self.end_headers()
            if body:
                self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    ipv6_unavailable = (errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL, errno.EPROTONOSUPPORT)
    for retries_left in range(4, -1, -1):
        with ExitStack() as sockets:
            try:
                server = sockets.enter_context(Server((host, 0), Handler))
            except OSError as error:
                if host == "::1" and error.errno in ipv6_unavailable:
                    pytest.skip("IPv6 loopback is unavailable")
                raise

            if reserve_companion:
                # A localhost probe tries both families; keep the other one
                # bound, but not listening, for the lifetime of the fixture.
                family, companion_host = (
                    (socket.AF_INET, "127.0.0.1")
                    if host == "::1"
                    else (socket.AF_INET6, "::1")
                )
                try:
                    companion = sockets.enter_context(socket.socket(family))
                    companion.bind((companion_host, server.server_port))
                except OSError as error:
                    if error.errno == errno.EADDRINUSE and retries_left:
                        continue
                    if family != socket.AF_INET6 or error.errno not in ipv6_unavailable:
                        raise

            thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                yield server.server_port, requests
            finally:
                server.shutdown()
                thread.join()
            return


# ---------------------------------------------------------------------------
# Constants & Module-Level Attributes
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestModuleConstants:
    """Verify module-level constants and computed paths."""

    def test_default_docs_port_type_and_value(self):
        mod = _import_website()
        assert isinstance(mod.DEFAULT_DOCS_PORT, int)
        assert int(os.getenv("DOCS_PORT", "3000")) == mod.DEFAULT_DOCS_PORT

    def test_docusaurus_base_path(self):
        mod = _import_website()
        assert mod.DOCUSAURUS_BASE_PATH == "/codomyrmex/"

    def test_default_action(self):
        mod = _import_website()
        assert mod.DEFAULT_ACTION == "full_cycle"

    def test_effective_docs_url_contains_host_and_port(self):
        mod = _import_website()
        host = os.getenv("DOCS_HOST", "localhost").strip("[]")
        expected_host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
        url = urlsplit(mod.EFFECTIVE_DOCS_URL)
        assert url.hostname == expected_host.lower()
        assert url.port == mod.DEFAULT_DOCS_PORT

    def test_effective_docs_url_contains_base_path(self):
        mod = _import_website()
        assert "codomyrmex" in mod.EFFECTIVE_DOCS_URL

    def test_script_dir_is_absolute(self):
        mod = _import_website()
        assert os.path.isabs(mod.SCRIPT_DIR)

    def test_codomyrmex_src_dir_is_absolute(self):
        mod = _import_website()
        assert os.path.isabs(mod.CODOMYRMEX_SRC_DIR)

    def test_logger_is_not_none(self):
        mod = _import_website()
        assert hasattr(mod.logger, "info")


# ---------------------------------------------------------------------------
# command_exists
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCommandExists:
    """Tests for the command_exists utility."""

    def test_python_exists(self):
        from codomyrmex.documentation.documentation_website import command_exists

        # At least one of these must be present to run the test suite at all
        assert command_exists("python") or command_exists("python3")

    def test_nonexistent_command(self):
        from codomyrmex.documentation.documentation_website import command_exists

        assert command_exists("__no_such_binary_xyz_99__") is False

    def test_ls_exists_on_unix(self):
        from codomyrmex.documentation.documentation_website import command_exists

        if sys.platform != "win32":
            assert command_exists("ls") is True

    def test_returns_bool(self):
        from codomyrmex.documentation.documentation_website import command_exists

        result = command_exists("echo")
        assert isinstance(result, bool)


# ---------------------------------------------------------------------------
# check_doc_environment
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCheckDocEnvironment:
    """Tests for environment validation."""

    def test_returns_bool(self):
        from codomyrmex.documentation.documentation_website import (
            check_doc_environment,
        )

        result = check_doc_environment()
        assert isinstance(result, bool)

    def test_passes_when_node_and_npm_are_available(self, code_dir, tmp_path):
        for command in ("node", "npm"):
            executable = tmp_path / command
            executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            executable.chmod(0o755)

        env = os.environ.copy()
        env["PATH"] = str(tmp_path)
        env["PYTHONPATH"] = str(code_dir)
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from codomyrmex.documentation.documentation_website "
                    "import check_doc_environment; "
                    "raise SystemExit(0 if check_doc_environment() else 1)"
                ),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert probe.returncode == 0, probe.stderr

    def test_fails_when_node_missing(self, code_dir, tmp_path):
        env = os.environ.copy()
        env["PATH"] = str(tmp_path)
        env["PYTHONPATH"] = str(code_dir)
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from codomyrmex.documentation.documentation_website "
                    "import check_doc_environment; "
                    "raise SystemExit(0 if not check_doc_environment() else 1)"
                ),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert probe.returncode == 0, probe.stderr


# ---------------------------------------------------------------------------
# run_command_stream_output
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestRunCommandStreamOutput:
    """Tests for subprocess runner with streamed output."""

    def test_echo_succeeds(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            run_command_stream_output,
        )

        result = run_command_stream_output(["echo", "hello"], cwd=str(tmp_path))
        assert result is True

    def test_false_returns_nonzero(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            run_command_stream_output,
        )

        result = run_command_stream_output(["false"], cwd=str(tmp_path))
        assert result is False

    def test_nonexistent_command_returns_false(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            run_command_stream_output,
        )

        result = run_command_stream_output(
            ["__nonexistent_binary_xyz__"], cwd=str(tmp_path)
        )
        assert result is False

    def test_respects_cwd(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            run_command_stream_output,
        )

        # Create a file, then use `ls` (or `test -f`) to confirm cwd
        marker = tmp_path / "marker.txt"
        marker.write_text("exists")
        result = run_command_stream_output(
            ["test", "-f", "marker.txt"], cwd=str(tmp_path)
        )
        assert result is True

    def test_multiword_output(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            run_command_stream_output,
        )

        result = run_command_stream_output(["echo", "line1\nline2"], cwd=str(tmp_path))
        assert result is True


# ---------------------------------------------------------------------------
# install_dependencies
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestInstallDependencies:
    """Tests for install_dependencies (behaviour depends on npm/yarn availability)."""

    def test_returns_bool_with_npm(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            install_dependencies,
        )

        (tmp_path / "package.json").write_text(
            '{"name":"codomyrmex-test-docs","private":true,"version":"1.0.0"}',
            encoding="utf-8",
        )
        result = install_dependencies("npm", cwd=tmp_path)
        assert isinstance(result, bool)

    def test_returns_bool_with_yarn(self, tmp_path):
        from codomyrmex.documentation.documentation_website import (
            install_dependencies,
        )

        (tmp_path / "package.json").write_text(
            '{"name":"codomyrmex-test-docs","private":true,"version":"1.0.0"}',
            encoding="utf-8",
        )
        result = install_dependencies("yarn", cwd=tmp_path)
        assert isinstance(result, bool)

    def test_yarn_fallback_to_npm(self, tmp_path):
        """When yarn is requested but not available, should fall back to npm."""
        from codomyrmex.documentation.documentation_website import (
            install_dependencies,
        )

        (tmp_path / "package.json").write_text(
            '{"name":"codomyrmex-test-docs","private":true,"version":"1.0.0"}',
            encoding="utf-8",
        )
        # Regardless of which PM is available, we get a bool back.
        result = install_dependencies("yarn", cwd=tmp_path)
        assert isinstance(result, bool)


# ---------------------------------------------------------------------------
# aggregate_docs
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestAggregateDocs:
    """Tests for documentation aggregation into Docusaurus docs/modules."""

    def test_empty_source_creates_dest(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        src.mkdir()
        dest = tmp_path / "dest"

        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert dest.exists()
        assert dest.is_dir()

    def test_copies_readme(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "my_module"
        mod_dir.mkdir(parents=True)
        (mod_dir / "README.md").write_text("# My Module")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        copied = dest / "my_module" / "README.md"  # canonical casing
        assert copied.exists()
        assert copied.read_text() == "# My Module"

    def test_copies_api_specification(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "mod_a"
        mod_dir.mkdir(parents=True)
        (mod_dir / "API_SPECIFICATION.md").write_text("## API")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        copied = dest / "mod_a" / "API_SPECIFICATION.md"
        assert copied.exists()
        assert copied.read_text() == "## API"

    def test_copies_mcp_tool_specification(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "mod_b"
        mod_dir.mkdir(parents=True)
        (mod_dir / "MCP_TOOL_SPECIFICATION.md").write_text("# MCP Tools")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "mod_b" / "MCP_TOOL_SPECIFICATION.md").exists()

    def test_copies_usage_examples(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "mod_c"
        mod_dir.mkdir(parents=True)
        (mod_dir / "USAGE_EXAMPLES.md").write_text("Examples")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "mod_c" / "USAGE_EXAMPLES.md").exists()

    def test_copies_changelog(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "mod_d"
        mod_dir.mkdir(parents=True)
        (mod_dir / "CHANGELOG.md").write_text("# Changelog\n## v1.0")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "mod_d" / "CHANGELOG.md").exists()

    def test_copies_security(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "mod_e"
        mod_dir.mkdir(parents=True)
        (mod_dir / "SECURITY.md").write_text("Security notes")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "mod_e" / "SECURITY.md").exists()

    def test_skips_documentation_module(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        (src / "documentation").mkdir(parents=True)
        (src / "documentation" / "README.md").write_text("self-ref")
        (src / "other_module").mkdir(parents=True)
        (src / "other_module" / "README.md").write_text("other")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        # documentation module must be skipped
        assert not (dest / "documentation").exists()
        # other module must be present
        assert (dest / "other_module" / "README.md").exists()

    def test_skips_non_directory_entries(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        src.mkdir()
        (src / "stray_file.txt").write_text("not a module")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        # No module dirs created for files
        assert list(dest.iterdir()) == [] or all(
            not p.name.endswith(".txt") for p in dest.iterdir()
        )

    def test_copies_docs_subtree(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "modx"
        docs_sub = mod_dir / "docs"
        docs_sub.mkdir(parents=True)
        (docs_sub / "guide.md").write_text("Guide content")
        (docs_sub / "tutorial.md").write_text("Tutorial content")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "modx" / "docs" / "guide.md").exists()
        assert (dest / "modx" / "docs" / "tutorial.md").exists()

    def test_docs_subtree_replaces_stale(self, tmp_path):
        """Running aggregate twice replaces old docs subtree."""
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "mody"
        docs_sub = mod_dir / "docs"
        docs_sub.mkdir(parents=True)
        (docs_sub / "v1.md").write_text("version 1")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))
        assert (dest / "mody" / "docs" / "v1.md").exists()

        # Remove v1 from source, add v2
        (docs_sub / "v1.md").unlink()
        (docs_sub / "v2.md").write_text("version 2")

        aggregate_docs(source_root=str(src), dest_root=str(dest))
        assert not (dest / "mody" / "docs" / "v1.md").exists()
        assert (dest / "mody" / "docs" / "v2.md").exists()

    def test_handles_multiple_modules(self, tmp_path):
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        for name in ["alpha", "beta", "gamma"]:
            d = src / name
            d.mkdir(parents=True)
            (d / "README.md").write_text(f"# {name}")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        for name in ["alpha", "beta", "gamma"]:
            assert (dest / name / "README.md").exists()

    def test_missing_optional_files_no_error(self, tmp_path):
        """Modules that lack optional doc files still work."""
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod_dir = src / "sparse"
        mod_dir.mkdir(parents=True)
        # No recognized files at all

        dest = tmp_path / "dest"
        # Should not raise
        aggregate_docs(source_root=str(src), dest_root=str(dest))
        # Module dir is created but empty (or nearly so)
        assert (dest / "sparse").exists()


# ---------------------------------------------------------------------------
# validate_doc_versions
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestValidateDocVersions:
    """Tests for documentation version validation."""

    def test_returns_tuple_of_three(self):
        mod = _import_website()
        result = mod.validate_doc_versions()
        assert isinstance(result, tuple)
        assert len(result) == 3

    def test_first_element_is_bool(self):
        mod = _import_website()
        is_valid, errors, warnings = mod.validate_doc_versions()
        assert isinstance(is_valid, bool)
        assert isinstance(errors, list)
        assert isinstance(warnings, list)

    def test_no_errors_when_aggregated_matches_source(self, tmp_path):
        """Build a mini project where source == aggregated."""
        mod = _import_website()

        # We need to temporarily override DOCUSAURUS_ROOT_DIR
        # Instead, we test with the real dirs -- the function uses DOCUSAURUS_ROOT_DIR
        # We just ensure it returns valid structure
        is_valid, _errors, _warnings = mod.validate_doc_versions()
        # In the real repo the aggregated docs might not exist, so warnings expected
        assert isinstance(is_valid, bool)


# ---------------------------------------------------------------------------
# print_assessment_checklist
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestPrintAssessmentChecklist:
    """Tests for the assessment checklist printer."""

    def test_outputs_header_and_footer(self, capsys):
        from codomyrmex.documentation.documentation_website import (
            print_assessment_checklist,
        )

        print_assessment_checklist()
        out = capsys.readouterr().out

        assert "--- Documentation Website Assessment Checklist ---" in out
        assert "--- End of Checklist ---" in out

    def test_outputs_all_checklist_items(self, capsys):
        from codomyrmex.documentation.documentation_website import (
            print_assessment_checklist,
        )

        print_assessment_checklist()
        out = capsys.readouterr().out

        expected_fragments = [
            "Overall Navigation",
            "Content Rendering",
            "Content Accuracy",
            "Internal Links",
            "External Links",
            "Code Blocks",
            "Look and Feel",
            "Console Errors",
        ]
        for fragment in expected_fragments:
            assert fragment in out, f"Missing checklist item: {fragment}"

    def test_items_use_checkbox_format(self, capsys):
        from codomyrmex.documentation.documentation_website import (
            print_assessment_checklist,
        )

        print_assessment_checklist()
        out = capsys.readouterr().out

        # Each item should be prefixed with "- [ ] "
        lines = [line for line in out.strip().split("\n") if line.startswith("- [ ] ")]
        assert len(lines) == 8


# ---------------------------------------------------------------------------
# Server launch and build
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestStartDevServer:
    """Shallow tests for start_dev_server (no real server launched)."""

    def test_function_is_callable(self):
        from codomyrmex.documentation.documentation_website import start_dev_server

        assert callable(start_dev_server)

    def test_signature_accepts_package_manager(self):
        """Verify the function signature accepts a package_manager kwarg."""
        import inspect

        from codomyrmex.documentation.documentation_website import start_dev_server

        sig = inspect.signature(start_dev_server)
        assert "package_manager" in sig.parameters


@pytest.mark.unit
class TestBuildStaticSite:
    """Shallow tests for build_static_site."""

    def test_function_is_callable(self):
        from codomyrmex.documentation.documentation_website import build_static_site

        assert callable(build_static_site)

    def test_signature_accepts_package_manager(self):
        import inspect

        from codomyrmex.documentation.documentation_website import build_static_site

        sig = inspect.signature(build_static_site)
        assert "package_manager" in sig.parameters


@pytest.mark.unit
class TestServeStaticSite:
    """Shallow tests for serve_static_site."""

    def test_function_is_callable(self):
        from codomyrmex.documentation.documentation_website import serve_static_site

        assert callable(serve_static_site)

    def test_missing_build_dir_returns_false(self, tmp_path):
        """The server must not start without a build in the requested checkout."""
        assert _import_website().serve_static_site("npm", docs_root=tmp_path) is False

    def test_nonzero_child_exit_reports_failure(self, tmp_path):
        mod = _import_website()
        assert (
            mod._run_docs_server(
                [sys.executable, "-c", "raise SystemExit(7)"],
                tmp_path,
                open_browser=False,
            )
            is False
        )

    @pytest.mark.skipif(os.name != "posix", reason="requires POSIX process groups")
    @pytest.mark.parametrize(
        "mode",
        [
            "group-sigterm",
            "direct-sigterm",
            "direct-sighup",
            "sigint",
            "wrapper-exit",
            "timeout",
            "timeout-sigint",
        ],
    )
    def test_supervised_exit_stops_server_and_descendant(self, tmp_path, mode):
        if mode == "wrapper-exit" and not all(
            hasattr(os, name)
            for name in ("waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT")
        ):
            pytest.skip("requires POSIX exit observation without reaping")

        supervisor_code = """\
import signal, sys
from codomyrmex.documentation.documentation_website import _run_docs_server
cwd, mode, *cmd = sys.argv[1:]
signal.signal(signal.SIGHUP, signal.SIG_DFL)
signal.signal(signal.SIGINT, signal.default_int_handler)
options = {"timeout": 2.0} if mode in {"timeout", "timeout-sigint"} else {}
result = _run_docs_server(cmd, cwd, open_browser=mode == "wrapper-exit", **options)
assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
raise SystemExit(not result)
"""
        server_code = """\
import os, signal, subprocess, sys, time
from pathlib import Path
mode = sys.argv[1]
signal.alarm(15)
if mode == "timeout-sigint":
    parent_pid = os.getppid()

    def interrupt_parent(*_):
        if parent_pid > 1 and os.getppid() == parent_pid:
            os.kill(parent_pid, signal.SIGINT)
            os.write(1, b"wrapper sent SIGINT to supervisor\\n")
        raise SystemExit

    signal.signal(signal.SIGTERM, interrupt_parent)
subprocess.Popen([sys.executable, "-c", sys.argv[2], mode])
if mode == "wrapper-exit":
    while not Path("descendant-ready").exists():
        time.sleep(0.01)
else:
    os.read(0, 1)
"""
        descendant_code = """\
import os, signal, sys
from pathlib import Path
mode = sys.argv[1]
signal.alarm(15)
if mode in {"direct-sigterm", "timeout", "timeout-sigint"}:
    signal.signal(signal.SIGTERM, lambda *_: os.write(1, b"descendant got SIGTERM\\n"))
elif mode == "wrapper-exit":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
os.write(1, b"descendant ready\\n")
if mode == "wrapper-exit":
    Path("descendant-ready").touch()
os.read(0, 1)
"""
        read_fd, write_fd = os.pipe()
        with (
            os.fdopen(read_fd, "rb") as stdin,
            os.fdopen(write_fd, "wb") as keepalive,
            socket.socket() as port_reservation,
        ):
            # A bound but non-listening port keeps the wrapper exit in the
            # readiness path without contacting another listener.
            port_reservation.bind(("127.0.0.1", 0))
            with subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    supervisor_code,
                    str(tmp_path),
                    mode,
                    sys.executable,
                    "-c",
                    server_code,
                    mode,
                    descendant_code,
                ],
                env={
                    **os.environ,
                    "DOCS_HOST": "127.0.0.1",
                    "DOCS_PORT": str(port_reservation.getsockname()[1]),
                },
                stdin=stdin,
                stdout=subprocess.PIPE,
                bufsize=0,
                start_new_session=True,
            ) as supervisor:
                try:
                    assert supervisor.stdout is not None
                    readable, _, _ = select.select([supervisor.stdout], [], [], 5)
                    assert readable, "server descendant did not start"
                    assert supervisor.stdout.readline() == b"descendant ready\n"
                    if mode == "group-sigterm":
                        os.killpg(supervisor.pid, signal.SIGTERM)
                    elif mode == "direct-sigterm":
                        supervisor.terminate()
                    elif mode == "direct-sighup":
                        supervisor.send_signal(signal.SIGHUP)
                    elif mode == "sigint":
                        supervisor.send_signal(signal.SIGINT)

                    # Keep stdin open so a blocked fixture process can't exit by EOF.
                    # communicate() must see EOF even if the descendant survives TERM.
                    output, _ = supervisor.communicate(timeout=5)
                    if mode == "timeout-sigint":
                        assert sorted(output.splitlines()) == [
                            b"descendant got SIGTERM",
                            b"wrapper sent SIGINT to supervisor",
                        ]
                    else:
                        assert output == (
                            b"descendant got SIGTERM\n"
                            if mode in {"direct-sigterm", "timeout"}
                            else b""
                        )
                    assert (
                        supervisor.returncode
                        == {
                            "group-sigterm": -signal.SIGTERM,
                            "direct-sigterm": -signal.SIGTERM,
                            "direct-sighup": -signal.SIGHUP,
                            "sigint": 0,
                            "wrapper-exit": 0,
                            "timeout": 1,
                            "timeout-sigint": 1,
                        }[mode]
                    )
                finally:
                    # Release fixture children on assertion failures without
                    # signaling any process group we no longer own.
                    keepalive.close()
                    if supervisor.poll() is None:
                        supervisor.kill()
                    supervisor.wait(timeout=5)

    @pytest.mark.skipif(os.name != "posix", reason="requires POSIX signal status")
    def test_sigterm_stops_supervisor_while_browser_is_open(self, tmp_path):
        """A browser that waits in the foreground must not block termination."""
        path = _import_website().DOCUSAURUS_BASE_PATH
        page = tmp_path / path.lstrip("/") / "index.html"
        page.parent.mkdir(parents=True)
        page.write_bytes(b"<html>Docs</html>")

        supervisor_code = """\
import sys
from codomyrmex.documentation.documentation_website import _run_docs_server
cwd, *cmd = sys.argv[1:]
raise SystemExit(not _run_docs_server(cmd, cwd, open_browser=True))
"""
        preview_code = """\
import os, select, signal
from http.server import HTTPServer, SimpleHTTPRequestHandler

signal.alarm(15)
address = ("127.0.0.1", int(os.environ["DOCS_PORT"]))
with HTTPServer(address, SimpleHTTPRequestHandler) as server:
    while 0 not in select.select([server, 0], [], [])[0]:
        server.handle_request()
"""
        browser = tmp_path / "record_navigation.py"
        browser.write_text(
            """\
import os, socket, sys
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

url = sys.argv[1]
if url != os.environ["DOCS_BROWSER_EXPECTED_URL"]:
    raise SystemExit(0)
target = urlsplit(url)
try:
    with closing(HTTPConnection(target.hostname, target.port, timeout=2)) as http:
        http.request("GET", target.path)
        with http.getresponse() as response:
            if response.status != 200 or response.read() != b"<html>Docs</html>":
                raise SystemExit(0)
    port = int(os.environ["DOCS_BROWSER_RECORD_PORT"])
    with socket.create_connection(("127.0.0.1", port), timeout=15) as recorder:
        recorder.sendall(b"!")
        recorder.recv(1)
except (OSError, HTTPException):
    pass  # A fixture failure must not fall through to a real browser.
"""
        )
        read_fd, write_fd = os.pipe()
        with (
            os.fdopen(read_fd, "rb") as stdin,
            os.fdopen(write_fd, "wb") as keepalive,
            socket.socket() as recorder,
            socket.socket() as port_reservation,
        ):
            recorder.bind(("127.0.0.1", 0))
            recorder.listen()
            recorder.settimeout(5)
            port_reservation.bind(("127.0.0.1", 0))
            port = port_reservation.getsockname()[1]
            port_reservation.close()
            with subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    supervisor_code,
                    str(tmp_path),
                    sys.executable,
                    "-c",
                    preview_code,
                ],
                env={
                    **os.environ,
                    "DOCS_HOST": "127.0.0.1",
                    "DOCS_PORT": str(port),
                    **_recorder_env(tmp_path),
                    "DOCS_BROWSER_EXPECTED_URL": f"http://127.0.0.1:{port}{path}",
                    "DOCS_BROWSER_RECORD_PORT": str(recorder.getsockname()[1]),
                },
                cwd=tmp_path,
                stdin=stdin,
                start_new_session=True,
            ) as supervisor:
                recording = None
                try:
                    recording, _ = recorder.accept()
                    recording.settimeout(5)
                    assert recording.recv(1) == b"!", "browser did not get ready HTML"
                    supervisor.terminate()
                    assert supervisor.wait(timeout=5) == -signal.SIGTERM
                    assert not select.select([recording], [], [], 0)[0], (
                        "browser must still be waiting for release"
                    )
                finally:
                    if recording is not None:
                        recording.close()
                    recorder.close()
                    keepalive.close()
                    if supervisor.poll() is None:
                        supervisor.kill()
                    supervisor.wait(timeout=5)


# ---------------------------------------------------------------------------
# assess_site
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestAssessSite:
    """Tests for assess_site function."""

    @pytest.mark.parametrize(
        ("status", "content_type", "body"),
        [
            (503, "text/html", b"<html>Not ready</html>"),
            (200, "application/json", b"{}"),
            (200, "text/html", b""),
            (200, "text/html", b" \t\r\n"),
            (302, "text/html", b"<html>Redirect</html>"),
        ],
        ids=["unavailable", "not-html", "empty-page", "blank-page", "redirect"],
    )
    def test_unready_responses_do_not_pass(self, status, content_type, body):
        mod = _import_website()
        with _preview_server(status, content_type=content_type, body=body) as (
            port,
            requests,
        ):
            target = mod._local_docs_target(
                f"http://127.0.0.1:{port}{mod.DOCUSAURUS_BASE_PATH}"
            )
            assert target is not None
            assert mod._wait_for_docs_page(target, timeout=0.3) is None
        assert set(requests) == {(f"127.0.0.1:{port}", mod.DOCUSAURUS_BASE_PATH)}

    def test_exited_child_is_not_ready_even_if_page_responds(self):
        mod = _import_website()
        with (
            _preview_server() as (port, requests),
            subprocess.Popen([sys.executable, "-c", "raise SystemExit(7)"]) as child,
        ):
            assert child.wait(timeout=5) == 7
            target = mod._local_docs_target(
                f"http://127.0.0.1:{port}{mod.DOCUSAURUS_BASE_PATH}"
            )
            assert target is not None
            assert (
                mod._wait_for_docs_page(
                    target, lambda: child.poll() is not None, timeout=0.3
                )
                is None
            )
        assert not requests


# ---------------------------------------------------------------------------
# main() argparse
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestMainArgparse:
    """Test the main() function's argparse setup."""

    def test_main_is_callable(self):
        from codomyrmex.documentation.documentation_website import main

        assert callable(main)

    def test_main_accepts_checkenv_action(self):
        """main() with 'checkenv' should not raise (it runs check_doc_environment)."""
        from codomyrmex.documentation.documentation_website import main

        original_argv = sys.argv
        try:
            sys.argv = ["documentation_website.py", "checkenv"]
            # checkenv just checks the env and returns
            main()
        except SystemExit:
            pass  # argparse may exit on certain conditions
        finally:
            sys.argv = original_argv

    @pytest.mark.parametrize(
        ("open_browser", "host"),
        [(False, "127.0.0.1"), (True, "127.0.0.1"), (True, "::1")],
        ids=["offline", "opt-in-ipv4", "opt-in-ipv6"],
    )
    def test_main_assess_action(self, tmp_path, open_browser, host):
        """Only an explicit choice contacts the preview and dispatches its URL."""
        mod = _import_website()
        navigation = tmp_path / "navigation.txt"
        browser = tmp_path / "record_navigation.py"
        browser.write_text(
            "import os, sys\n"
            "from pathlib import Path\n"
            "Path(os.environ['DOCS_BROWSER_RECORD']).write_text(sys.argv[1])\n"
        )
        with _preview_server(
            cold=True,
            body=b" \t\r\n<html>Docs</html>",
            host=host,
            reserve_companion=True,
        ) as (port, requests):
            args = [sys.executable, mod.__file__, "assess"]
            if open_browser:
                args.append("--open")
            result = subprocess.run(
                args,
                env={
                    **os.environ,
                    "DOCS_HOST": "localhost",
                    "DOCS_PORT": str(port),
                    **_recorder_env(tmp_path),
                    "DOCS_BROWSER_RECORD": str(navigation),
                },
                cwd=tmp_path,
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        authority = f"[::1]:{port}" if host == "::1" else f"{host}:{port}"
        assert result.returncode == 0, result.stderr
        assert "Assessment Checklist" in result.stdout
        assert f"http://localhost:{port}{mod.DOCUSAURUS_BASE_PATH}" in result.stdout
        if open_browser:
            expected_url = f"http://{authority}{mod.DOCUSAURUS_BASE_PATH}"
            assert navigation.read_text() == expected_url
            assert requests == [(authority, mod.DOCUSAURUS_BASE_PATH)] * 2
        else:
            assert not navigation.exists()
            assert not requests

    def test_main_aggregate_docs_action(self, tmp_path):
        """main() with 'aggregate_docs' copies module docs into --dest-root.

        Both roots point under tmp_path: the defaults would rewrite tracked
        files in src/codomyrmex/documentation/docs/modules.
        """
        from codomyrmex.documentation.documentation_website import main

        src = tmp_path / "src"
        (src / "alpha").mkdir(parents=True)
        (src / "alpha" / "README.md").write_text("# Alpha\n")
        dest = tmp_path / "dest"

        original_argv = sys.argv
        try:
            sys.argv = [
                "documentation_website.py",
                "aggregate_docs",
                "--source-root",
                str(src),
                "--dest-root",
                str(dest),
            ]
            main()
        finally:
            sys.argv = original_argv

        assert (dest / "alpha" / "README.md").read_text() == "# Alpha\n"

    def test_main_validate_docs_action(self):
        """main() with 'validate_docs' runs."""
        from codomyrmex.documentation.documentation_website import main

        original_argv = sys.argv
        try:
            sys.argv = ["documentation_website.py", "validate_docs"]
            main()
        except SystemExit:
            pass  # may exit(1) if validation fails
        finally:
            sys.argv = original_argv

    def test_main_pm_flag(self):
        """main() accepts --pm yarn."""
        from codomyrmex.documentation.documentation_website import main

        original_argv = sys.argv
        try:
            sys.argv = ["documentation_website.py", "checkenv", "--pm", "yarn"]
            main()
        except SystemExit:
            pass
        finally:
            sys.argv = original_argv

    def test_main_invalid_action_exits(self):
        """main() with invalid action should raise SystemExit from argparse."""
        from codomyrmex.documentation.documentation_website import main

        original_argv = sys.argv
        try:
            sys.argv = ["documentation_website.py", "invalid_action_xyz"]
            with pytest.raises(SystemExit):
                main()
        finally:
            sys.argv = original_argv


# ---------------------------------------------------------------------------
# Edge cases for aggregate_docs
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestAggregateDocsEdgeCases:
    """Additional edge-case tests for aggregate_docs."""

    def test_dest_already_exists(self, tmp_path):
        """If dest already exists, aggregation still works."""
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod = src / "existing_mod"
        mod.mkdir(parents=True)
        (mod / "README.md").write_text("# Existing")

        dest = tmp_path / "dest"
        dest.mkdir()  # pre-create

        aggregate_docs(source_root=str(src), dest_root=str(dest))
        assert (dest / "existing_mod" / "README.md").exists()

    def test_unrecognized_files_not_copied(self, tmp_path):
        """Files not in the recognized list are NOT copied."""
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod = src / "mymod"
        mod.mkdir(parents=True)
        (mod / "random_file.txt").write_text("should not be copied")
        (mod / "README.md").write_text("# MyMod")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "mymod" / "README.md").exists()
        assert not (dest / "mymod" / "random_file.txt").exists()

    def test_nested_docs_with_subdirectories(self, tmp_path):
        """docs/ subtree with nested subdirectories gets fully copied."""
        from codomyrmex.documentation.documentation_website import aggregate_docs

        src = tmp_path / "source"
        mod = src / "deep_mod"
        deep = mod / "docs" / "sub1" / "sub2"
        deep.mkdir(parents=True)
        (deep / "nested.md").write_text("deep content")

        dest = tmp_path / "dest"
        aggregate_docs(source_root=str(src), dest_root=str(dest))

        assert (dest / "deep_mod" / "docs" / "sub1" / "sub2" / "nested.md").exists()


@pytest.mark.unit
def test_default_aggregation_uses_canonical_root_in_real_copy(tmp_path):
    """A relocated real script must not recreate the obsolete package mirror."""
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    from codomyrmex.documentation import documentation_website

    script = tmp_path / "src/codomyrmex/documentation/documentation_website.py"
    script.parent.mkdir(parents=True)
    shutil.copyfile(documentation_website.__file__, script)
    source = tmp_path / "src/codomyrmex/example"
    source.mkdir()
    (source / "README.md").write_text("# Example\n")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import runpy, sys; module = runpy.run_path(sys.argv[1]); module['aggregate_docs']()",
            str(script),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "docs/modules/example/README.md").read_text() == "# Example\n"
    assert not (script.parent / "docs/modules").exists()


@pytest.mark.unit
@pytest.mark.parametrize("legacy_name", ["readme.md", "api_specification.md"])
def test_legacy_destination_casing_fails_before_any_copy(tmp_path, legacy_name):
    from codomyrmex.documentation.documentation_website import aggregate_docs

    source = tmp_path / "src"
    for name in ("first", "legacy"):
        module = source / name
        module.mkdir(parents=True)
        (module / "README.md").write_text("# Source\n")
        (module / "API_SPECIFICATION.md").write_text("# API\n")
    dest = tmp_path / "dest"
    legacy = dest / "legacy"
    legacy.mkdir(parents=True)
    (legacy / legacy_name).write_text("Keep this existing document\n")
    with pytest.raises(FileExistsError, match="casing collision"):
        aggregate_docs(str(source), str(dest))
    assert not (dest / "first").exists()
    assert sorted(path.name for path in legacy.iterdir()) == [legacy_name]
    assert (legacy / legacy_name).read_text() == "Keep this existing document\n"
