"""Zero-mock unit tests for physical_generators Ollama and prompt task handlers."""

from __future__ import annotations

import http.server
import importlib.util
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from tests.support.repo_paths import PACKAGE_ROOT, REPO_ROOT

from codomyrmex.agents.droid.generators import physical_generators
from codomyrmex.agents.droid.generators.physical_generators import (
    ollama_module,
    prompt_engineering,
)
from codomyrmex.agents.droid.generators.physical_generators import (
    tasks as physical_tasks,
)

pytestmark = pytest.mark.unit


def _make_temp_checkout(tmp_path: Path, name: str = "checkout") -> Path:
    root = tmp_path / name
    (root / "src" / "codomyrmex" / "agents" / "ai_code_editing").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "codomyrmex"\n',
        encoding="utf-8",
    )
    return root


def _make_importable_checkout(tmp_path: Path, name: str = "import_checkout") -> Path:
    """Create a temp checkout whose package tree overlays the real repo package."""
    root = tmp_path / name
    pkg_dir = root / "src" / "codomyrmex"
    agents_dir = pkg_dir / "agents"
    ai_dir = agents_dir / "ai_code_editing"
    ai_dir.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "codomyrmex"\n',
        encoding="utf-8",
    )

    for entry in PACKAGE_ROOT.iterdir():
        if entry.name == "agents":
            continue
        (pkg_dir / entry.name).symlink_to(entry)

    real_agents = PACKAGE_ROOT / "agents"
    for entry in real_agents.iterdir():
        if entry.name == "ai_code_editing":
            continue
        (agents_dir / entry.name).symlink_to(entry)

    real_ai = real_agents / "ai_code_editing"
    for entry in real_ai.iterdir():
        (ai_dir / entry.name).symlink_to(entry)

    return root


def _start_loopback_ollama(
    *,
    response_content: str = "actual-server-output",
    status: int = 200,
    error_body: str = "upstream failure",
) -> tuple[http.server.ThreadingHTTPServer, threading.Thread, list[dict[str, Any]]]:
    received: list[dict[str, Any]] = []

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw) if raw else {}
            received.append({"path": self.path, "payload": payload})
            if status != 200:
                encoded = error_body.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
                return

            body = json.dumps(
                {
                    "message": {"role": "assistant", "content": response_content},
                    "done": True,
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            body = json.dumps({"models": []}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return None

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, received


def _load_module_from_path(module_path: Path, module_name: str) -> Any:
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestOllamaModuleGenerator:
    """Verify generated Ollama integration layout, HTTP behavior, and write safety."""

    def test_default_checkout_root_resolves_to_repo_root(self) -> None:
        resolved = physical_tasks._resolve_checkout_root()
        assert resolved == REPO_ROOT
        assert (resolved / "pyproject.toml").is_file()
        assert (resolved / "src" / "codomyrmex").is_dir()

    def test_generates_importable_real_integration_and_no_fake_client(
        self, tmp_path: Path
    ) -> None:
        checkout = _make_importable_checkout(tmp_path)

        result = ollama_module(
            prompt="Create Ollama integration",
            description="C3 real Ollama integration",
            project_root=checkout,
        )
        assert "created" in result.lower()

        integration_path = (
            checkout
            / "src"
            / "codomyrmex"
            / "agents"
            / "ai_code_editing"
            / "ollama_integration.py"
        )
        test_path = (
            checkout
            / "tests"
            / "unit"
            / "agents"
            / "ai_code_editing"
            / "test_ollama_integration.py"
        )
        assert integration_path.is_file()
        assert test_path.is_file()

        # No fabricated echo client and no nested duplicate src/codomyrmex tree.
        assert not (integration_path.parent / "ollama_client.py").exists()
        assert not (checkout / "src" / "codomyrmex" / "src").exists()
        assert not (checkout / "src" / "codomyrmex" / "ai_code_editing").exists()

        env = os.environ.copy()
        env["PYTHONPATH"] = str(checkout / "src")
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import inspect; "
                    "from codomyrmex.agents.ai_code_editing.ollama_integration "
                    "import generate_with_ollama; "
                    "print(inspect.getfile(generate_with_ollama))"
                ),
            ],
            env=env,
            cwd=str(checkout),
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        assert Path(proc.stdout.strip()).resolve() == integration_path.resolve()

        pytest_proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", str(test_path)],
            env=env,
            cwd=str(checkout),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert pytest_proc.returncode == 0, pytest_proc.stdout + pytest_proc.stderr

    def test_generated_integration_posts_loopback_chat_and_returns_server_body(
        self, tmp_path: Path
    ) -> None:
        checkout = _make_temp_checkout(tmp_path)
        ollama_module(
            prompt="Generate Ollama wrapper",
            description="Loopback round-trip test",
            project_root=checkout,
        )
        integration_path = (
            checkout
            / "src"
            / "codomyrmex"
            / "agents"
            / "ai_code_editing"
            / "ollama_integration.py"
        )
        mod = _load_module_from_path(integration_path, "_generated_ollama_integration")

        server, thread, received = _start_loopback_ollama(
            response_content="deterministic-server-reply-42"
        )
        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            output = mod.generate_with_ollama(
                "unique-user-prompt-xyz",
                model="qwen2.5-coder:7b",
                base_url=base_url,
                timeout=5.0,
                system="Respond concisely.",
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5.0)

        assert output == "deterministic-server-reply-42"
        assert "unique-user-prompt-xyz" not in output
        assert received == [
            {
                "path": "/api/chat",
                "payload": {
                    "model": "qwen2.5-coder:7b",
                    "messages": [
                        {"role": "system", "content": "Respond concisely."},
                        {"role": "user", "content": "unique-user-prompt-xyz"},
                    ],
                    "stream": False,
                },
            }
        ]

    def test_generated_integration_raises_on_http_error_and_non_loopback_url(
        self, tmp_path: Path
    ) -> None:
        checkout = _make_temp_checkout(tmp_path)
        ollama_module(
            prompt="Generate Ollama wrapper",
            description="Failure path test",
            project_root=checkout,
        )
        integration_path = (
            checkout
            / "src"
            / "codomyrmex"
            / "agents"
            / "ai_code_editing"
            / "ollama_integration.py"
        )
        mod = _load_module_from_path(integration_path, "_generated_ollama_error_test")

        with pytest.raises(ValueError, match="localhost address"):
            mod.generate_with_ollama("hello", base_url="https://remote.example:11434")

        server, thread, received = _start_loopback_ollama(
            status=500, error_body="model failed to load"
        )
        try:
            base_url = f"http://127.0.0.1:{server.server_port}"
            with pytest.raises(RuntimeError, match="500"):
                mod.generate_with_ollama("hello", base_url=base_url, timeout=5.0)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5.0)

        assert len(received) == 1
        assert received[0]["path"] == "/api/chat"

    def test_idempotent_repeat_and_refuses_conflicting_overwrite(
        self, tmp_path: Path
    ) -> None:
        checkout = _make_temp_checkout(tmp_path)
        first = ollama_module(
            prompt="first run",
            description="Initial generation",
            project_root=checkout,
        )
        second = ollama_module(
            prompt="second run",
            description="Idempotent repeat",
            project_root=checkout,
        )
        assert "created" in first.lower()
        assert "up to date" in second.lower()

        integration_path = (
            checkout
            / "src"
            / "codomyrmex"
            / "agents"
            / "ai_code_editing"
            / "ollama_integration.py"
        )
        test_path = (
            checkout
            / "tests"
            / "unit"
            / "agents"
            / "ai_code_editing"
            / "test_ollama_integration.py"
        )
        custom_code = "# user-authored integration\n"
        integration_path.write_text(custom_code, encoding="utf-8")
        test_path.unlink()

        with pytest.raises(FileExistsError):
            ollama_module(
                prompt="conflict run",
                description="Must refuse overwrite",
                project_root=checkout,
            )
        assert integration_path.read_text(encoding="utf-8") == custom_code
        assert not test_path.exists()

    def test_rejects_site_packages_and_non_checkout_roots(self, tmp_path: Path) -> None:
        fake_installed = tmp_path / "venv" / "lib" / "python3.12" / "site-packages"
        (fake_installed / "src" / "codomyrmex").mkdir(parents=True)
        (fake_installed / "pyproject.toml").write_text(
            '[project]\nname = "codomyrmex"\n',
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="installed packages"):
            ollama_module(
                prompt="install write",
                description="Must reject site-packages",
                project_root=fake_installed,
            )

        not_a_checkout = tmp_path / "plain_dir"
        not_a_checkout.mkdir()
        with pytest.raises(ValueError, match=r"pyproject\.toml"):
            ollama_module(
                prompt="invalid root",
                description="Must reject non-checkout",
                project_root=not_a_checkout,
            )


class TestPromptEngineeringAndRemovedHandlers:
    """Verify prompt_engineering safety and removal of acknowledgment-only handlers."""

    def test_prompt_engineering_preserves_existing_maintained_utilities(
        self, tmp_path: Path
    ) -> None:
        checkout = _make_temp_checkout(tmp_path)
        ai_dir = checkout / "src" / "codomyrmex" / "agents" / "ai_code_editing"
        maintained_py = ai_dir / "prompt_composition.py"
        maintained_md = ai_dir / "PROMPT_ENGINEERING.md"
        original_py = "# maintained prompt composition utility\n"
        original_md = "# Maintained Prompt Engineering Guide\n"
        maintained_py.write_text(original_py, encoding="utf-8")
        maintained_md.write_text(original_md, encoding="utf-8")

        prompt_engineering(
            prompt="update templates",
            description="Must preserve maintained prompt files",
            project_root=checkout,
        )

        assert maintained_py.read_text(encoding="utf-8") == original_py
        assert maintained_md.read_text(encoding="utf-8") == original_md
        assert (ai_dir / "prompt_templates" / "system_template.md").is_file()
        assert (ai_dir / "prompt_templates" / "task_template.md").is_file()
        assert (ai_dir / "prompt_templates" / "context_template.md").is_file()
        assert not (checkout / "src" / "codomyrmex" / "ai_code_editing").exists()

    def test_acknowledgment_only_handlers_removed_from_tasks_and_exports(self) -> None:
        for removed in ("refactor_todo_processing", "testing_and_docs"):
            assert not hasattr(physical_tasks, removed)
            assert not hasattr(physical_generators, removed)
            assert removed not in physical_generators.__all__
