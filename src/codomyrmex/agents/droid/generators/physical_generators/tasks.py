"""Task generator functions for physical management."""

from __future__ import annotations

import time
from pathlib import Path
from textwrap import dedent

from codomyrmex.agents.droid.generators.physical_generators.content_generators import (
    generate_physical_init_content,
    generate_physical_manager_content,
    generate_physical_simulation_content,
    generate_sensor_integration_content,
)
from codomyrmex.agents.droid.generators.physical_generators.doc_generators import (
    generate_physical_api_spec,
    generate_physical_docs_content,
    generate_physical_examples,
    generate_physical_readme_content,
    generate_physical_requirements,
    generate_physical_tests,
)
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


def _write_module_files(module_path: Path) -> list[str]:
    """Write all source/doc files for the physical management module."""
    files_created = []
    writes = [
        ("__init__.py", generate_physical_init_content()),
        ("object_manager.py", generate_physical_manager_content()),
        ("simulation_engine.py", generate_physical_simulation_content()),
        ("sensor_integration.py", generate_sensor_integration_content()),
        ("README.md", generate_physical_readme_content()),
        ("API_SPECIFICATION.md", generate_physical_api_spec()),
        ("requirements.txt", generate_physical_requirements()),
    ]
    for filename, content in writes:
        (module_path / filename).write_text(content)
        files_created.append(filename)

    (module_path / "examples" / "basic_usage.py").write_text(
        generate_physical_examples()
    )
    files_created.append("examples/basic_usage.py")

    (module_path / "tests" / "test_object_manager.py").write_text(
        generate_physical_tests()
    )
    files_created.append("tests/test_object_manager.py")

    (module_path / "docs" / "architecture.md").write_text(
        generate_physical_docs_content()
    )
    files_created.append("docs/architecture.md")

    return files_created


def create_physical_management_module(*, prompt: str, description: str) -> str:
    """Create a comprehensive physical object management module for Codomyrmex."""
    module_name = "physical_management"
    module_path = (
        Path(__file__).parent.parent.parent.parent.parent
        / "src"
        / "codomyrmex"
        / module_name
    )

    module_path.mkdir(exist_ok=True)
    (module_path / "docs").mkdir(exist_ok=True)
    (module_path / "tests").mkdir(exist_ok=True)
    (module_path / "examples").mkdir(exist_ok=True)

    files_created = _write_module_files(module_path)

    logger.info(
        "Physical management module created at %s",
        module_path,
        extra={"description": description},
    )
    return f"Physical management module created with {len(files_created)} files"


def test_statistics_display(*, prompt: str, description: str) -> str:
    """Test the enhanced real-time statistics display system."""
    # Simulate different task execution times to show statistics
    task_times = []

    for i in range(3):
        start_time = time.time()

        # Simulate varying task durations
        if i == 0:
            time.sleep(0.5)  # Fast task
        elif i == 1:
            time.sleep(1.0)  # Medium task
        else:
            time.sleep(0.3)  # Another fast task

        duration = time.time() - start_time
        task_times.append(duration)

        print(f"Task {i + 1} completed in {duration:.3f}s")

    # Calculate statistics
    avg_time = sum(task_times) / len(task_times)
    min_time = min(task_times)
    max_time = max(task_times)

    print("\n📊 Test Statistics:")
    print(f"   Average task time: {avg_time:.3f}s")
    print(f"   Fastest task: {min_time:.3f}s")
    print(f"   Slowest task: {max_time:.3f}s")

    logger.info(
        "Statistics test completed: avg=%.3fs",
        avg_time,
        extra={"description": description},
    )
    return f"Statistics test completed: {len(task_times)} tasks processed"


def _resolve_checkout_root(project_root: Path | str | None = None) -> Path:
    """Return the validated Codomyrmex source checkout root.

    Rejects installed site-packages trees and arbitrary directories so generators
    never silently mutate an installed dependency or create a nested
    ``src/codomyrmex/src/codomyrmex`` tree.
    """
    if project_root is not None:
        candidate = Path(project_root).resolve()
    else:
        here = Path(__file__).resolve()
        candidate = next(
            (
                parent
                for parent in here.parents
                if (parent / "pyproject.toml").is_file()
                and (parent / "src" / "codomyrmex").is_dir()
            ),
            None,
        )
        if candidate is None:
            raise RuntimeError(
                "Cannot locate a Codomyrmex source checkout containing "
                "pyproject.toml and src/codomyrmex; pass project_root explicitly."
            )

    if "site-packages" in candidate.parts or "dist-packages" in candidate.parts:
        raise ValueError(
            f"Refusing to write generated files inside installed packages: {candidate}"
        )
    if (
        not (candidate / "pyproject.toml").is_file()
        or not (candidate / "src" / "codomyrmex").is_dir()
    ):
        raise ValueError(
            "project_root must be a Codomyrmex source checkout containing "
            f"pyproject.toml and src/codomyrmex: {candidate}"
        )
    return candidate


def _write_generated_files(files: dict[Path, str]) -> tuple[list[Path], list[Path]]:
    """Write generated files idempotently without overwriting conflicting files."""
    conflicts = [
        path
        for path, content in files.items()
        if path.exists() and path.read_text(encoding="utf-8") != content
    ]
    if conflicts:
        joined = ", ".join(str(path) for path in conflicts)
        raise FileExistsError(
            f"Refusing to overwrite existing non-generated files: {joined}"
        )

    written: list[Path] = []
    unchanged: list[Path] = []
    for path, content in files.items():
        if path.exists():
            unchanged.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written, unchanged


def prompt_engineering(
    *,
    prompt: str,
    description: str,
    project_root: Path | str | None = None,
) -> str:
    """Create prompt templates and composition utilities without clobbering user work.

    Writes missing assets under ``src/codomyrmex/agents/ai_code_editing`` inside the
    validated Codomyrmex checkout, skipping any pre-existing maintained files rather
    than overwriting them.
    """
    checkout_root = _resolve_checkout_root(project_root)
    ai_dir = checkout_root / "src" / "codomyrmex" / "agents" / "ai_code_editing"
    templates_dir = ai_dir / "prompt_templates"

    desired_files = {
        ai_dir / "prompt_composition.py": dedent(
            '''\
            """Utilities for composing system, task, and context prompts."""

            from codomyrmex.logging_monitoring import get_logger

            logger = get_logger(__name__)


            def compose_prompt(
                system: str | None,
                task: str | None,
                context: str | None,
            ) -> str:
                """Join non-empty prompt sections with blank lines."""
                parts = [
                    part.strip()
                    for part in ((system or ""), (task or ""), (context or ""))
                    if part and part.strip()
                ]
                return "\\n\\n".join(parts)
            '''
        ),
        templates_dir / "system_template.md": (
            "# System Prompt\n\nFollow project rules. Be precise, safe, and testable.\n"
        ),
        templates_dir / "task_template.md": (
            "# Task Prompt\n\nDescribe the goal, constraints, and success criteria.\n"
        ),
        templates_dir / "context_template.md": (
            "# Context\n\nInclude relevant files, interfaces, and environment details.\n"
        ),
        ai_dir / "PROMPT_ENGINEERING.md": (
            "# Prompt Engineering\n\n"
            "- Real utilities live in `prompt_composition.py`.\n"
            "- Templates live in `prompt_templates/`.\n"
            "- Handlers must be real and executable.\n"
        ),
    }

    created = 0
    preserved = 0
    for path, content in desired_files.items():
        if path.exists():
            preserved += 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        created += 1

    logger.info(
        "Prompt engineering assets processed (created=%d, preserved=%d) at %s",
        created,
        preserved,
        ai_dir,
        extra={"description": description},
    )
    return (
        f"Prompt engineering templates and utilities processed "
        f"({created} created, {preserved} preserved)"
    )


def _ollama_integration_source() -> str:
    return dedent(
        '''\
        """Ollama code-generation wrapper backed by ``codomyrmex.agents.llm_client``."""

        from __future__ import annotations

        from codomyrmex.agents.llm_client import AgentRequest, OllamaClient
        from codomyrmex.config_management.defaults import DEFAULT_OLLAMA_URL


        def generate_with_ollama(
            prompt: str,
            model: str = "llama3.1",
            *,
            base_url: str = DEFAULT_OLLAMA_URL,
            timeout: float = 120.0,
            system: str | None = None,
        ) -> str:
            """Generate text via the real loopback-only ``OllamaClient`` HTTP API."""
            client = OllamaClient(model=model, base_url=base_url)
            metadata = {"system": system} if system else {}
            response = client.execute(
                AgentRequest(prompt=prompt, metadata=metadata, timeout=timeout)
            )
            if not response.is_success():
                raise RuntimeError(response.error or "Ollama request failed")
            return response.content


        __all__ = ["generate_with_ollama"]
        '''
    )


def _ollama_integration_test_source() -> str:
    return dedent(
        '''\
        """Loopback HTTP tests for generated ``ollama_integration``."""

        from __future__ import annotations

        import http.server
        import json
        import threading

        import pytest

        from codomyrmex.agents.ai_code_editing.ollama_integration import (
            generate_with_ollama,
        )


        def test_generate_with_ollama_returns_server_response() -> None:
            received: list[dict[str, object]] = []

            class _ChatHandler(http.server.BaseHTTPRequestHandler):
                def do_POST(self) -> None:
                    length = int(self.headers.get("Content-Length", "0"))
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    received.append(payload)
                    body = json.dumps(
                        {
                            "message": {
                                "role": "assistant",
                                "content": "computed-server-answer",
                            },
                            "done": True,
                        }
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def log_message(self, format: str, *args: object) -> None:
                    return None

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ChatHandler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base_url = f"http://127.0.0.1:{server.server_port}"
                output = generate_with_ollama(
                    "hello",
                    model="test-model",
                    base_url=base_url,
                    timeout=5.0,
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5.0)

            assert output == "computed-server-answer"
            assert "hello" not in output
            assert received == [
                {
                    "model": "test-model",
                    "messages": [{"role": "user", "content": "hello"}],
                    "stream": False,
                }
            ]


        def test_generate_with_ollama_rejects_non_loopback_url() -> None:
            with pytest.raises(ValueError, match="localhost address"):
                generate_with_ollama("hello", base_url="http://example.com:11434")
        '''
    )


def ollama_module(
    *,
    prompt: str,
    description: str,
    project_root: Path | str | None = None,
) -> str:
    """Generate a real Ollama integration wrapper and loopback HTTP test."""
    checkout_root = _resolve_checkout_root(project_root)
    ai_dir = checkout_root / "src" / "codomyrmex" / "agents" / "ai_code_editing"
    test_path = (
        checkout_root
        / "tests"
        / "unit"
        / "agents"
        / "ai_code_editing"
        / "test_ollama_integration.py"
    )

    written, unchanged = _write_generated_files(
        {
            ai_dir / "ollama_integration.py": _ollama_integration_source(),
            test_path: _ollama_integration_test_source(),
        }
    )

    logger.info(
        "Ollama integration files synced (written=%d, unchanged=%d) under %s",
        len(written),
        len(unchanged),
        checkout_root,
        extra={"description": description},
    )
    if written:
        return f"Ollama integration created ({len(written)} files written)"
    return "Ollama integration already up to date"
