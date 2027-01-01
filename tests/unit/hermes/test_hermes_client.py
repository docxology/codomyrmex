"""Tests for agents.hermes.client_pkg — HermesClient dual-backend.

Zero-Mock: Tests verify real client instantiation and method signatures.
Backend-dependent behavior is exercised with deterministic local command paths.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.support.isolated_git import branches, isolated_git_repo

from codomyrmex.agents.hermes.client_pkg import HermesClient

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

# ── Client instantiation ─────────────────────────────────────────────


class TestHermesClientInit:
    """Verify client initialization and backend selection."""

    def test_default_init(self) -> None:
        client = HermesClient()
        assert client is not None

    def test_active_backend_property(self) -> None:
        client = HermesClient()
        backend = client.active_backend
        assert backend in ("cli", "ollama", "none")

    def test_repr(self) -> None:
        client = HermesClient()
        r = repr(client)
        assert "HermesClient" in r


class TestHermesClientMethods:
    """Verify client method signatures exist and are callable."""

    def test_list_skills_returns_dict(self) -> None:
        client = HermesClient()
        skills = client.list_skills()
        assert isinstance(skills, dict)

    def test_get_hermes_status(self) -> None:
        client = HermesClient()
        status = client.get_hermes_status()
        assert isinstance(status, dict)

    def test_get_version_returns_str_or_none(self) -> None:
        """get_version() should return a version string or None (v0.2.0)."""
        client = HermesClient()
        version = client.get_version()
        assert version is None or isinstance(version, str)

    def test_run_doctor_returns_dict(self) -> None:
        """run_doctor() should return a dict with 'success' key (v0.2.0)."""
        client = HermesClient()
        result = client.run_doctor()
        assert isinstance(result, dict)
        assert "success" in result

    def test_execute_returns_error_response_for_unavailable_provider(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Execute remains observable when the configured CLI fails locally.

        A test must not depend on whether a developer has a live Hermes
        installation or provider credentials.  ``false`` is a deterministic
        POSIX command: it exercises the CLI response/error boundary without
        starting a model, contacting a provider, or waiting on a timeout.
        """
        from codomyrmex.agents.core.base import AgentRequest

        monkeypatch.setenv("OPENROUTER_API_KEY", "test-only-not-a-credential")
        client = HermesClient(
            config={
                "hermes_backend": "cli",
                "hermes_command": "false",
                "hermes_timeout": 2,
            }
        )
        request = AgentRequest(prompt="offline deterministic execution")
        response = client.execute(request)
        assert response is not None
        assert response.error is not None
        assert "Hermes CLI failed" in response.error


class TestHermesClientSessionManagement:
    """Verify session management methods work with the SQLite store."""

    def test_get_session_stats_returns_dict(self) -> None:
        """get_session_stats() should return a dict with expected keys."""
        client = HermesClient()
        stats = client.get_session_stats()
        assert isinstance(stats, dict)
        assert "session_count" in stats
        assert "db_size_bytes" in stats

    def test_set_system_prompt_creates_session(self) -> None:
        """set_system_prompt() should create a session if it doesn't exist."""
        client = HermesClient()
        session_id = "test-set-prompt-session"
        result = client.set_system_prompt(session_id, "You are a helpful assistant.")
        assert result is True

    def test_export_session_markdown_unknown_returns_none(self) -> None:
        """export_session_markdown() should return None for unknown sessions."""
        client = HermesClient()
        result = client.export_session_markdown("nonexistent-session-id")
        assert result is None

    def test_export_session_markdown_existing_session(self) -> None:
        """export_session_markdown() should return a string for existing sessions."""
        client = HermesClient()
        session_id = "test-export-session"
        # Create session with a system prompt
        client.set_system_prompt(session_id, "Test system prompt.")
        result = client.export_session_markdown(session_id)
        assert result is not None
        assert isinstance(result, str)
        assert "Test system prompt" in result

    def test_get_session_detail_unknown_returns_none(self) -> None:
        """get_session_detail() should return None for unknown sessions."""
        client = HermesClient()
        result = client.get_session_detail("nonexistent-session-id")
        assert result is None

    def test_get_session_detail_existing_session(self) -> None:
        """get_session_detail() should return detail dict for existing sessions."""
        client = HermesClient()
        session_id = "test-detail-session"
        client.set_system_prompt(session_id, "Detail test prompt.")
        result = client.get_session_detail(session_id)
        assert result is not None
        assert isinstance(result, dict)
        assert "session_id" in result
        assert result["session_id"] == session_id

    def test_fork_session_unknown_returns_none(self) -> None:
        """fork_session() should return None for unknown source sessions."""
        client = HermesClient()
        result = client.fork_session("nonexistent-session-id")
        assert result is None

    def test_fork_session_creates_child(self) -> None:
        """fork_session() should create a child session with parent's messages."""
        client = HermesClient()
        parent_id = "test-fork-parent"
        client.set_system_prompt(parent_id, "Parent system prompt.")
        child = client.fork_session(parent_id, new_name="forked-child")
        assert child is not None
        assert child.session_id != parent_id
        assert child.name == "forked-child"
        # Verify child has the parent's messages
        assert len(child.messages) > 0

    def test_session_merge(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from codomyrmex.agents.hermes.client_pkg import HermesClient

        client = HermesClient()
        client._session_db_path = ":memory:"

        s1 = "test-merge-1"
        s2 = "test-merge-2"

        # We need to manually add messages to the DB because
        # set_system_prompt reopens an SQLiteSessionStore(self._session_db_path) which,
        # for ":memory:", might create a fresh in-memory DB each time!
        # Let's use a temporary file instead of :memory:
        import os
        import tempfile

        fd, temp_db = tempfile.mkstemp()
        os.close(fd)
        client._session_db_path = temp_db
        try:
            client.set_system_prompt(s1, "Prompt 1")
            client.set_system_prompt(s2, "Prompt 2")
            result = client.session_merge("test-merge-dest", [s1, s2])
            assert result is True

            merged = client.get_session_detail("test-merge-dest")
            assert merged is not None
            assert merged["session_id"] == "test-merge-dest"
        finally:
            os.remove(temp_db)


class TestHermesClientAdvancedOperations:
    """Verify worktrees, loops, and external operations with graceful error handling."""

    def test_create_and_cleanup_worktree(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A real throwaway repository instead of replacing subprocess.run with
        # a stub (which the zero-mock policy forbids and which made the test
        # assert nothing about git).
        repo = isolated_git_repo(tmp_path, monkeypatch)
        client = HermesClient()
        worktree = client.create_worktree("test-worktree")
        assert worktree is not None
        assert worktree.is_dir()
        assert "hermes/test-worktree" in branches(repo)

        assert client.cleanup_worktree("test-worktree") is True
        assert not worktree.exists()
        assert "hermes/test-worktree" not in branches(repo)
        assert client.cleanup_worktree("test-worktree") is False

    def test_batch_execute(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from codomyrmex.agents.hermes.client_pkg import HermesClient

        # Mock class-level execute to catch thread spawns
        monkeypatch.setattr(
            HermesClient,
            "execute",
            lambda *args, **kwargs: type(
                "Mock",
                (),
                {
                    "is_success": lambda: True,
                    "content": "ok",
                    "error": None,
                    "metadata": {},
                    "execution_time": 0.1,
                },
            ),
        )
        client = HermesClient()

        results = client.batch_execute(["prompt 1", "prompt 2"], parallel=True)
        assert len(results) == 2
        assert all(isinstance(r, dict) for r in results)

    def test_gateway_methods(self, tmp_path: Path) -> None:
        client = HermesClient(config={"hermes_command": str(tmp_path / "missing")})
        status = client.get_gateway_status()
        assert status["success"] is False
        assert status["instances"] == []
        assert "not available" in status["error"]

        info = client.get_model_info("test/model")
        assert info["model_id"] == "test/model"
        assert info["provider"] == "test"

        command = client.send_gateway_command("ping")
        assert command["success"] is False
        assert "not available" in command["error"]

    def test_install_skill(self, tmp_path: Path) -> None:
        client = HermesClient(config={"hermes_command": str(tmp_path / "missing")})
        result = client.install_skill("https://example.invalid/repo")
        assert result["success"] is False
        assert "not available" in result["error"]

    def test_scaffold_fastmcp(self, tmp_path: Path) -> None:
        client = HermesClient(config={"hermes_command": str(tmp_path / "missing")})
        target = tmp_path / "project"
        result = client.scaffold_fastmcp(str(target), "test_mcp")
        assert result["success"], result["error"]
        assert (target / "test_mcp" / "server.py").is_file()

    def test_run_coverage_loop(self, tmp_path: Path) -> None:
        client = HermesClient(config={"hermes_command": str(tmp_path / "missing")})
        missing = tmp_path / "missing-tests"
        result = client._run_coverage_loop(str(missing))
        assert result["status"] == "error"
        assert "does not exist" in result["message"]
        assert str(missing) in result["message"]

    def test_heal_environment_refuses_packages_outside_the_allowlist(self) -> None:
        """The refusal path is the only one a test may take.

        The allowlisted path runs a real `uv add <pkg>` in the process working
        directory. From the suite that is the repository root, where `uv add`
        re-resolves the project environment against `.python-version` and
        deletes and recreates `.venv` while every other test imports from it.
        Measured on the 3.12 matrix leg before this check existed: `.venv`
        finished the run as a 3.11 environment holding 165 packages, and 109
        tests failed in unrelated modules. The unlisted path decides before any
        subprocess starts, so it is both safe and the contract worth asserting.
        """
        client = HermesClient()
        result = client._heal_environment("surely-not-allowlisted-pkg")
        assert result["success"] is False
        assert "not in auto-heal allowlist" in result["output"]
        assert "surely-not-allowlisted-pkg" in result["output"]
