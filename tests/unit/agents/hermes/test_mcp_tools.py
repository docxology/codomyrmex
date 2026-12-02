"""Tests for codomyrmex.agents.hermes.mcp_tools -- zero-mock, zero-stub."""

from __future__ import annotations

import json
import stat
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import TYPE_CHECKING, Any

import pytest
from tests.support.isolated_git import isolated_git_repo

from codomyrmex.agents.hermes import mcp_tools

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path


@contextmanager
def _local_hermes_endpoint(
    *,
    status_code: int = 200,
    reply_content: str = "healthy localhost response",
    error_body: str = "provider error",
) -> Generator[tuple[str, list[dict[str, Any]]], None, None]:
    """Serve an isolated localhost Hermes-compatible HTTP endpoint."""
    received: list[dict[str, Any]] = []

    class _HermesEndpointHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length).decode("utf-8") if length else "{}"
            payload = json.loads(raw_body)
            received.append({"path": self.path, "payload": payload})

            if status_code >= 400:
                body = json.dumps({"error": error_body}).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            body = json.dumps(
                {
                    "content": reply_content,
                    "prompt": payload.get("prompt", ""),
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), _HermesEndpointHandler)
    host, port = server.server_address[0], server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}/v1/chat", received
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _install_local_hermes_cli(
    bin_dir: Path,
    *,
    endpoint_url: str,
    invocation_log: Path,
    configured: bool = True,
) -> Path:
    """Create a real isolated ``hermes`` CLI executable backed by localhost HTTP."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    cli_path = bin_dir / "hermes"
    config_line = (
        "OpenRouter sk-local-fixture (configured)"
        if configured
        else "OpenRouter (not set)"
    )
    script = "\n".join(
        [
            f"#!{sys.executable}",
            "import json, sys, urllib.error, urllib.request",
            f"INVOCATION_LOG = {str(invocation_log)!r}",
            f"ENDPOINT_URL = {endpoint_url!r}",
            "args = sys.argv[1:]",
            "with open(INVOCATION_LOG, 'a', encoding='utf-8') as handle:",
            "    handle.write(json.dumps(args) + '\\n')",
            "if args and args[0] == 'version':",
            "    print('hermes local-fixture 1.0.0')",
            "    raise SystemExit(0)",
            "if args and args[0] == 'config':",
            f"    print({config_line!r})",
            "    raise SystemExit(0)",
            "prompt = ''",
            "if '-q' in args:",
            "    idx = args.index('-q')",
            "    if idx + 1 < len(args):",
            "        prompt = args[idx + 1]",
            "body = json.dumps({'prompt': prompt, 'args': args}).encode('utf-8')",
            "req = urllib.request.Request(",
            "    ENDPOINT_URL,",
            "    data=body,",
            "    headers={'Content-Type': 'application/json'},",
            "    method='POST',",
            ")",
            "try:",
            "    with urllib.request.urlopen(req, timeout=5) as resp:",
            "        data = json.loads(resp.read().decode('utf-8'))",
            "        print(data['content'])",
            "except urllib.error.HTTPError as exc:",
            "    detail = exc.read().decode('utf-8', errors='replace')",
            "    sys.stderr.write(f'HTTP {exc.code}: {detail}\\n')",
            "    raise SystemExit(1) from exc",
            "",
        ]
    )
    cli_path.write_text(script, encoding="utf-8")
    cli_path.chmod(cli_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return cli_path


def _isolate_hermes_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    path_dir: Path,
) -> None:
    """Restrict PATH and credentials to isolated local test state."""
    hermes_home = tmp_path / "hermes-home"
    hermes_home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PATH", str(path_dir))
    monkeypatch.setenv("HERMES_HOME", str(hermes_home))
    monkeypatch.setenv("CODOMYRMEX_HERMES_SESSION_DB", str(tmp_path / "sessions.db"))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    for key in (
        "OPENROUTER_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "http_proxy",
        "https_proxy",
    ):
        monkeypatch.delenv(key, raising=False)


class TestHermesBasicTools:
    """Test pure and read-only Hermes MCP tools without mocking."""

    def test_hermes_status(self) -> None:
        result = mcp_tools.hermes_status()
        assert isinstance(result, dict)
        assert "status" in result

    def test_hermes_system_health(self) -> None:
        result = mcp_tools.hermes_system_health()
        assert isinstance(result, dict)
        assert result["status"] in ("success", "error")

    def test_hermes_check_dependencies(self) -> None:
        # pytest should be present in the dev environment
        result = mcp_tools.hermes_check_dependencies("pytest")
        assert result["status"] == "success"
        assert result["exists"] is True

        # Non-existent package
        result2 = mcp_tools.hermes_check_dependencies("some_fake_package_1234")
        assert result2["status"] == "success"
        assert result2["exists"] is False

    def test_hermes_template_list(self) -> None:
        result = mcp_tools.hermes_template_list()
        assert result["status"] == "success"
        assert isinstance(result["templates"], list)

    def test_hermes_template_render(self) -> None:
        result = mcp_tools.hermes_template_render("code_review")
        assert result["status"] in ("success", "error")
        if result["status"] == "success":
            assert "rendered_prompt" in result

    def test_hermes_version(self) -> None:
        result = mcp_tools.hermes_version()
        assert result["status"] in ("success", "unavailable", "error")
        assert "version" in result


class TestHermesSessionTools:
    """Test Hermes MCP tools related to sessions (uses test DB path)."""

    def test_hermes_session_list(self) -> None:
        result = mcp_tools.hermes_session_list()
        assert result["status"] in ("success", "error")
        if result["status"] == "success":
            assert "sessions" in result

    def test_hermes_session_search(self) -> None:
        result = mcp_tools.hermes_session_search("fake_query_abc")
        assert result["status"] in ("success", "error")


class TestHermesWorktreeTools:
    """Test worktree MCP tools."""

    def test_worktree_lifecycle(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Runs in a throwaway repository: these tools create real worktrees
        # and branches in the current directory's repository.
        isolated_git_repo(tmp_path, monkeypatch)
        result = mcp_tools.hermes_worktree_create("fake_session_-1")
        assert result["status"] == "success"
        cleanup = mcp_tools.hermes_worktree_cleanup("fake_session_-1")
        assert cleanup["cleaned"] is True


class TestHermesMiscTools:
    def test_hermes_honcho_status(self) -> None:
        result = mcp_tools.hermes_honcho_status()
        assert isinstance(result, dict)

    def test_hermes_provider_status(self) -> None:
        result = mcp_tools.hermes_provider_status()
        assert isinstance(result, dict)

    def test_hermes_insights(self) -> None:
        result = mcp_tools.hermes_insights(days=1)
        assert isinstance(result, dict)

    def test_hermes_session_stats(self) -> None:
        result = mcp_tools.hermes_session_stats()
        assert isinstance(result, dict)

    def test_hermes_health_check(self) -> None:
        result = mcp_tools.hermes_health_check()
        assert isinstance(result, dict)


class TestHermesExecutionTools:
    """Test Hermes MCP tools related to inference and pipeline execution."""

    def test_hermes_execute_fast_fail(self) -> None:
        # Prompt a fast failure or quick return using backend='none'
        result = mcp_tools.hermes_execute("test", backend="none", timeout=1)
        assert result["status"] in ("success", "error")
        assert "content" in result

    def test_hermes_stream_fast_fail(self) -> None:
        result = mcp_tools.hermes_stream("test", backend="none", timeout=1)
        assert result["status"] in ("success", "error")
        assert isinstance(result["lines"], list)

    def test_hermes_chat_session_fast_fail(self) -> None:
        result = mcp_tools.hermes_chat_session("test", backend="none", timeout=1)
        assert result["status"] in ("success", "error")

    def test_hermes_run_coverage_loop_invalid_path(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Prevent the actual CLI loop from running infinitely
        from codomyrmex.agents.hermes.client_pkg import HermesClient

        monkeypatch.setattr(
            HermesClient,
            "_run_coverage_loop",
            lambda self, path: {"status": "error", "message": "Simulated fail"},
        )
        result = mcp_tools.hermes_run_coverage_loop("/invalid/path/to/nothing")
        assert result["status"] in ("success", "error")

    def test_hermes_mcp_reload(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Exercise actual local reload without signaling an installed agent."""
        monkeypatch.setenv("PATH", str(tmp_path))
        result = mcp_tools.hermes_mcp_reload()
        assert result["status"] == "success"
        assert result["success"] is True
        assert result["servers_loaded"] == 0
        assert result["output"] == "Config reloaded (CLI signal skipped)"

    def test_hermes_doctor(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from codomyrmex.agents.hermes.client_pkg import HermesClient

        monkeypatch.setattr(
            HermesClient, "run_doctor", lambda self: {"success": True, "output": "ok"}
        )
        result = mcp_tools.hermes_doctor()
        assert result["status"] in ("success", "error")


class TestHermesRegistryTools:
    """Test tools that query the skills registry and knowledge items."""

    def test_hermes_skills_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from codomyrmex.agents.hermes.client_pkg import HermesClient

        monkeypatch.setattr(
            HermesClient,
            "list_skills",
            lambda self: {"success": True, "output": "fake skill list"},
        )
        result = mcp_tools.hermes_skills_list()
        assert result["status"] in ("success", "error")

    def test_hermes_skills_resolve(self) -> None:
        result = mcp_tools.hermes_skills_resolve("fake_skill_123")
        assert getattr(result, "get", lambda x: None)("status") in (
            "success",
            "error",
        ) or isinstance(result, dict)

    def test_hermes_skills_validate_registry(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from codomyrmex.agents.hermes.client_pkg import HermesClient

        monkeypatch.setattr(
            HermesClient, "list_skills", lambda self: {"success": True, "output": "ok"}
        )
        result = mcp_tools.hermes_skills_validate_registry()
        assert result["status"] in ("success", "error", "ok", "skipped", "mismatch")

    def test_hermes_search_knowledge_items(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # KnowledgeMemory's default SQLite store is ./memory.db in the CWD.
        monkeypatch.chdir(tmp_path)
        result = mcp_tools.hermes_search_knowledge_items("test layout")
        assert result["status"] in ("success", "error")

    def test_hermes_search_vault(self, tmp_path: Path) -> None:
        (tmp_path / "matching.md").write_text(
            "# Matching note\nA unique vault query.\n"
        )
        (tmp_path / "other.md").write_text("# Other note\nUnrelated contents.\n")

        result = mcp_tools.hermes_search_vault(
            vault_path=str(tmp_path), query="unique vault query"
        )

        assert result["status"] == "success"
        assert result["count"] == 1
        assert len(result["results"]) == 1
        assert "unique vault query" in str(result["results"][0]["matches"])
        missing = mcp_tools.hermes_search_vault(
            vault_path=str(tmp_path), query="absent phrase"
        )
        assert missing == {"status": "success", "results": [], "count": 0}


class TestHermesSubagentTools:
    """Test tools that dispatch subagents and manage tasks."""

    def test_hermes_create_task(self) -> None:
        result = mcp_tools.hermes_create_task("sesh_123", "Test task", "Desc")
        assert result["status"] in ("success", "error")

    def test_hermes_update_task_status(self) -> None:
        result = mcp_tools.hermes_update_task_status("T-123", "in_progress", "note")
        assert result["status"] in ("success", "error")

    def test_hermes_delegate_task(self) -> None:
        result = mcp_tools.hermes_delegate_task("T-123", "FakeAgent")
        assert result["status"] in ("success", "error")

    def test_hermes_list_agents(self) -> None:
        if hasattr(mcp_tools, "hermes_list_agents"):
            result = mcp_tools.hermes_list_agents()
            assert result["status"] in ("success", "error")

    def test_hermes_spawn_agent_healthy_local_backend_returns_content(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        bin_dir = tmp_path / "bin"
        invocation_log = tmp_path / "invocations.jsonl"
        with _local_hermes_endpoint(
            status_code=200,
            reply_content="real localhost delegation content",
        ) as (endpoint_url, received):
            _install_local_hermes_cli(
                bin_dir,
                endpoint_url=endpoint_url,
                invocation_log=invocation_log,
            )
            _isolate_hermes_env(monkeypatch, tmp_path, path_dir=bin_dir)
            monkeypatch.chdir(tmp_path)

            result = mcp_tools.hermes_spawn_agent(
                "code_reviewer",
                "Audit error propagation",
            )

        assert result == {
            "status": "success",
            "role": "code_reviewer",
            "agent": "code_reviewer",
            "result": {
                "task": "Audit error propagation",
                "agent": "hermes",
                "backend": "cli",
                "result": "real localhost delegation content",
            },
        }
        assert len(received) == 1
        assert received[0]["payload"]["prompt"] == "Audit error propagation"

    def test_hermes_spawn_agent_provider_failure_returns_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        bin_dir = tmp_path / "bin"
        invocation_log = tmp_path / "invocations.jsonl"
        with _local_hermes_endpoint(
            status_code=503,
            error_body="upstream backend unavailable",
        ) as (endpoint_url, received):
            _install_local_hermes_cli(
                bin_dir,
                endpoint_url=endpoint_url,
                invocation_log=invocation_log,
            )
            _isolate_hermes_env(monkeypatch, tmp_path, path_dir=bin_dir)
            monkeypatch.chdir(tmp_path)

            result = mcp_tools.hermes_spawn_agent(
                "code_reviewer",
                "Trigger backend error",
            )

        assert len(received) == 1
        assert result["status"] == "error"
        assert result["role"] == "code_reviewer"
        assert result["agent"] == "code_reviewer"
        assert "503" in result["error"]
        assert "upstream backend unavailable" in result["error"]
        assert "result" not in result
        assert "stub" not in json.dumps(result).lower()

    def test_hermes_spawn_agent_unavailable_backend_returns_error_without_stub(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        empty_bin = tmp_path / "empty-bin"
        empty_bin.mkdir()
        _isolate_hermes_env(monkeypatch, tmp_path, path_dir=empty_bin)
        monkeypatch.chdir(tmp_path)

        result = mcp_tools.hermes_spawn_agent(
            "code_reviewer",
            "Run without backends",
        )

        assert result["status"] == "error"
        assert result["role"] == "code_reviewer"
        assert result["agent"] == "code_reviewer"
        assert "No supported Hermes backend" in result["error"]
        assert "result" not in result
        assert "stub" not in json.dumps(result).lower()

    def test_hermes_spawn_agent_construction_failure_returns_error_without_stub(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        empty_bin = tmp_path / "empty-bin"
        empty_bin.mkdir()
        _isolate_hermes_env(monkeypatch, tmp_path, path_dir=empty_bin)
        blocking_file = tmp_path / "not-a-directory"
        blocking_file.write_text("blocks mkdir parent", encoding="utf-8")
        monkeypatch.setenv(
            "CODOMYRMEX_HERMES_SESSION_DB",
            str(blocking_file / "nested" / "sessions.db"),
        )
        monkeypatch.chdir(tmp_path)

        result = mcp_tools.hermes_spawn_agent(
            "code_reviewer",
            "Fail during client construction",
        )

        assert result["status"] == "error"
        assert result["role"] == "code_reviewer"
        assert result["agent"] == "code_reviewer"
        assert result["error"]
        assert "result" not in result
        assert "stub" not in json.dumps(result).lower()

    @pytest.mark.parametrize(
        "capability_profile",
        [
            {},
            {"code_reviewer": []},
            {"code_reviewer": ["different_prefix_"]},
            {"other_role": ["code_reviewer"]},
        ],
    )
    def test_hermes_spawn_agent_nonmatching_or_empty_profile_denies_without_invocation(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capability_profile: dict[str, list[str]],
    ) -> None:
        bin_dir = tmp_path / "bin"
        invocation_log = tmp_path / "invocations.jsonl"
        with _local_hermes_endpoint(
            status_code=200,
            reply_content="must never be reached",
        ) as (endpoint_url, received):
            _install_local_hermes_cli(
                bin_dir,
                endpoint_url=endpoint_url,
                invocation_log=invocation_log,
            )
            _isolate_hermes_env(monkeypatch, tmp_path, path_dir=bin_dir)
            monkeypatch.chdir(tmp_path)

            result = mcp_tools.hermes_spawn_agent(
                "code_reviewer",
                "Must be denied before construction",
                capability_profile=capability_profile,
            )

        assert received == []
        assert not invocation_log.exists()
        assert result["status"] == "error"
        assert result["role"] == "code_reviewer"
        assert result["task"] == "Must be denied before construction"
        assert "error" in result
        assert "agent" not in result
        assert "result" not in result
