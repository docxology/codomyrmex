"""Shared pytest fixtures and configuration for Codomyrmex testing."""

import asyncio
import contextlib
import functools
import gc
import hashlib
import json
import logging
import os
import sys
import tempfile
import weakref
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

# Hypothesis seeds NumPy's RNG when available; on some Python/NumPy combos that
# import chain fails (e.g. ImportError: cannot import name randbits). Property
# tests here do not require NumPy-backed entropy. Force on (not setdefault) so
# a shell value cannot disable it; codomyrmex/conftest.py also sets this in
# pytest_configure.
os.environ["HYPOTHESIS_NO_NPY"] = "1"

# Tests create figures for assertions and must never initialize the macOS GUI
# backend.  The GUI backend opens native transports that can outlive a test
# and become PytestUnraisableExceptionWarning failures under strict warnings.
# Applications remain free to select an interactive backend before importing
# Codomyrmex's visualization modules.
os.environ["MPLBACKEND"] = "Agg"
try:
    import matplotlib as mpl

    mpl.use("Agg", force=True)
except ImportError:
    pass

# Collection can instantiate clients in marker expressions before function
# fixtures exist. Give every pytest worker a process-local persistence root,
# then narrow it to ``tmp_path`` inside the autouse fixture below.
_PROCESS_TEST_STATE_HANDLE = tempfile.TemporaryDirectory(
    prefix=f"codomyrmex-pytest-{os.getpid()}-"
)
_PROCESS_TEST_STATE = Path(_PROCESS_TEST_STATE_HANDLE.name)
os.environ["CODOMYRMEX_TRUST_LEDGER_PATH"] = str(
    _PROCESS_TEST_STATE / "trust-ledger.json"
)
os.environ["CODOMYRMEX_HERMES_SESSION_DB"] = str(
    _PROCESS_TEST_STATE / "hermes-sessions.db"
)
os.environ["HERMES_HOME"] = str(_PROCESS_TEST_STATE / "hermes-home")

# pytest-asyncio 1.3 briefly swaps event-loop policies around each async test.
# On Python 3.13, its compatibility lookup creates an idle loop when no loop
# is installed and restores that loop without owning its cleanup.  Keep one
# explicitly owned idle loop available for that hand-off and close it at the
# end of the session so strict ResourceWarning runs remain deterministic.
_TEST_BOOTSTRAP_LOOP: asyncio.AbstractEventLoop | None = None

# Every asyncio loop created during the session, tracked weakly so idle loops
# can be closed between tests without scanning the whole heap. The previous
# implementation walked gc.get_objects() in both setup and teardown of every
# test; with ML libraries imported the heap holds millions of objects, which
# made each test pay seconds of overhead and stretched CI past its timeout.
_CREATED_LOOPS: weakref.WeakSet[asyncio.AbstractEventLoop] = weakref.WeakSet()
_original_base_event_loop_init = asyncio.BaseEventLoop.__init__


@functools.wraps(_original_base_event_loop_init)
def _tracking_base_event_loop_init(self, *args, **kwargs):
    _original_base_event_loop_init(self, *args, **kwargs)
    _CREATED_LOOPS.add(self)


cast("Any", asyncio.BaseEventLoop).__init__ = _tracking_base_event_loop_init


def _patch_hypothesis_is_local_module_file() -> None:
    """Third-party lazy loaders may set ``__file__`` to a non-str sentinel; Hypothesis 6.151+ then crashes in ``is_local_module_file``."""
    try:
        import hypothesis.internal.conjecture.providers as _prov
        from hypothesis.internal import constants_ast as _hca
    except ImportError:
        return
    cached = _hca.is_local_module_file
    _orig = getattr(cached, "__wrapped__", None)
    if _orig is None:
        return

    def _safe(path: str) -> bool:
        if not isinstance(path, str):
            return False
        return _orig(path)

    _wrapped = functools.lru_cache(4096)(_safe)
    _hca.is_local_module_file = _wrapped
    _prov.is_local_module_file = _wrapped


_patch_hypothesis_is_local_module_file()

import subprocess

import pytest
import yaml

from codomyrmex.logging_monitoring import get_logger
from tests.support.event_loop import ensure_current_event_loop
from tests.support.figures import close_loaded_figures
from tests.support.git_temp_repository import (
    TemporaryRepositoryError,
    isolate_from_parent_repositories,
    probe_git_init,
)
from tests.support.stray_paths import StrayPathPlugin, guard_mode
from tests.support.uv_spawns import UvSpawnGuard

# Git finds a repository by walking up from the working directory, so a temporary
# directory that is not a repository itself (`git init` refused by a sandbox, or a
# test that uses a non-repository on purpose) resolves to whatever repository
# encloses the temp root, and branch, commit and config commands land there. Stop
# that walk at the temp root for the whole process, before collection, so every
# subprocess and session fixture inherits it. The `git_ceiling_at_base_temp`
# fixture adds pytest's base temp, which `--basetemp` can place elsewhere.
isolate_from_parent_repositories(tempfile.gettempdir())


def pytest_configure(config):
    """Register custom pytest markers."""
    os.environ["HYPOTHESIS_NO_NPY"] = "1"
    global _TEST_BOOTSTRAP_LOOP
    _TEST_BOOTSTRAP_LOOP = ensure_current_event_loop()
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "bench: Opt-in benchmark and timing tests")
    config.addinivalue_line("markers", "benchmark: Opt-in pytest-benchmark tests")
    config.addinivalue_line("markers", "performance: Performance test suite")
    _register_stray_path_guard(config)
    _register_uv_spawn_guard(config)


def _register_stray_path_guard(config: pytest.Config) -> None:
    """Report paths that tests leave in the repository (tests/support/stray_paths.py)."""
    try:
        mode = guard_mode()
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    if mode == "off":
        return
    config.pluginmanager.register(
        StrayPathPlugin(config, _TESTS_ROOT.parent, mode), "codomyrmex-stray-paths"
    )


def _register_uv_spawn_guard(config: pytest.Config) -> None:
    """Fail a test that spawns an environment-mutating uv command.

    The suite shares one virtual environment; `uv add`/`sync`/`lock`/`remove`
    rebuild it against `.python-version` while the session imports from it. The
    static gate reads argv from the test tree, which cannot see a spawn that
    production code performs on a test's behalf, so the rule is enforced at the
    spawn as well (tests/support/uv_spawns.py).
    """
    config.pluginmanager.register(
        UvSpawnGuard(config, _TESTS_ROOT.parent), "codomyrmex-uv-spawns"
    )


def _close_event_loop(candidate: asyncio.AbstractEventLoop) -> None:
    """Close a test-created loop, tolerating partially closed selectors."""
    if candidate.is_closed() or candidate.is_running():
        return
    try:
        candidate.close()
    except (OSError, ValueError):
        # A third-party runner can close an event loop's self-pipe before
        # marking the loop closed. Finish the cleanup at the selector level
        # so pytest teardown itself does not become the source of a failure.
        selector = getattr(candidate, "_selector", None)
        if selector is not None:
            with contextlib.suppress(OSError, ValueError):
                selector.close()
        candidate._closed = True


def _close_orphaned_event_loops() -> None:
    """Close idle loops left behind by synchronous test helpers/plugins."""
    for candidate in list(_CREATED_LOOPS):
        if candidate is _TEST_BOOTSTRAP_LOOP:
            continue
        _close_event_loop(candidate)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    """Close idle sync-test loops before pytest checks unraisable warnings."""
    if item.get_closest_marker("asyncio") is None:
        _close_orphaned_event_loops()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_teardown(item: pytest.Item, nextitem: pytest.Item | None) -> None:
    """Close orphaned sync-test loops before pytest collects unraisable warnings."""
    if item.get_closest_marker("asyncio") is None:
        _close_orphaned_event_loops()
    if _TEST_BOOTSTRAP_LOOP is not None and not _TEST_BOOTSTRAP_LOOP.is_closed():
        asyncio.set_event_loop(_TEST_BOOTSTRAP_LOOP)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Close the loop owned by the test harness before pytest unconfigures."""
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        current_loop = None
    for candidate in gc.get_objects():
        candidate_type = type(candidate)
        if asyncio.BaseEventLoop not in candidate_type.__mro__:
            continue
        if candidate.is_closed() or candidate.is_running() or candidate is current_loop:
            continue
        _close_event_loop(candidate)
    if _TEST_BOOTSTRAP_LOOP is not None and not _TEST_BOOTSTRAP_LOOP.is_closed():
        _TEST_BOOTSTRAP_LOOP.close()
    asyncio.set_event_loop(None)


_TESTS_ROOT = Path(__file__).parent.resolve()


def _is_performance_test_path(path: Path) -> bool:
    """Return whether *path* belongs to the opt-in performance suite."""
    try:
        relative = path.resolve().relative_to(_TESTS_ROOT)
    except ValueError:
        return False
    return bool(relative.parts) and relative.parts[0] == "performance"


def pytest_itemcollected(item: pytest.Item) -> None:
    """Apply all benchmark aliases before pytest evaluates ``-m`` filters."""
    if _is_performance_test_path(Path(str(item.path))):
        item.add_marker(pytest.mark.bench)
        item.add_marker(pytest.mark.benchmark)
        item.add_marker(pytest.mark.performance)


@pytest.fixture
def project_root():
    """Fixture providing the project root path."""
    return Path(__file__).parent.parent


@pytest.fixture
def code_dir():
    """Fixture providing the code directory path."""
    return Path(__file__).parent.parent / "src"


@pytest.fixture
def temp_env_file(tmp_path):
    """Fixture providing a temporary .env file path."""
    return tmp_path / ".env"


@pytest.fixture
def sample_markdown_file(tmp_path):
    """Fixture providing a sample markdown file."""
    md_file = tmp_path / "sample.md"
    md_file.write_text(
        "# Sample Document\n\nThis is sample markdown content.", encoding="utf-8"
    )
    return md_file


@pytest.fixture
def sample_json_file(tmp_path):
    """Fixture providing a sample JSON file."""
    json_file = tmp_path / "sample.json"
    data = {"name": "Test", "value": 42, "items": ["a", "b", "c"]}
    json_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return json_file


@pytest.fixture
def sample_yaml_file(tmp_path):
    """Fixture providing a sample YAML file."""
    yaml_file = tmp_path / "sample.yaml"
    yaml_content = """name: Test
value: 42
items:
  - a
  - b
  - c
"""
    yaml_file.write_text(yaml_content, encoding="utf-8")
    return yaml_file


@pytest.fixture
def sample_yaml_file_with_yaml(tmp_path):
    """Fixture providing a sample YAML file (requires yaml library)."""
    yaml_file = sample_yaml_file(tmp_path)
    yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
    return yaml_file


@pytest.fixture
def sample_text_file(tmp_path):
    """Fixture providing a sample text file."""
    text_file = tmp_path / "sample.txt"
    text_file.write_text("This is plain text content.", encoding="utf-8")
    return text_file


@pytest.fixture
def sample_code_with_vulnerability(tmp_path):
    """Fixture providing sample code with potential security issues."""
    code_file = tmp_path / "vulnerable.py"
    code_content = """import os
password = "secret123"  # pragma: allowlist secret
def login(username, pwd):
    if pwd == password:
        return True
    return False
"""
    code_file.write_text(code_content, encoding="utf-8")
    return code_file


@pytest.fixture(autouse=True)
def isolate_matplotlib_figures() -> Iterator[None]:
    """Keep pyplot's figure registry from leaking between tests on a worker.

    Leaked figures accumulate per xdist worker until matplotlib's
    20-open-figures RuntimeWarning (an error here) fails an unrelated later
    test (tests/support/figures.py).
    """
    close_loaded_figures()
    yield
    close_loaded_figures()


@pytest.fixture(scope="session", autouse=True)
def git_ceiling_at_base_temp(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Extend the Git ceiling set at import to pytest's base temp directory."""
    isolate_from_parent_repositories(tmp_path_factory.getbasetemp())


@pytest.fixture(scope="session")
def git_init_creates_repository(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Error each requesting test when `git init` cannot create a repository here.

    The probe runs once per session; pytest re-raises its error for every test
    that requests the fixture, so Git-dependent tests fail fast with the reason
    instead of running against a directory that is not a repository. Tests that
    need no Git repository are unaffected.
    """
    reason = probe_git_init(tmp_path_factory.mktemp("git-init-probe"))
    if reason is not None:
        raise TemporaryRepositoryError(reason)


@pytest.fixture(autouse=True)
def setup_test_environment(request: pytest.FixtureRequest):
    """Set up an isolated environment, including per-test trust persistence."""
    os.environ["HYPOTHESIS_NO_NPY"] = "1"
    # Ensure we're in test mode
    original_test_mode = os.environ.get("CODOMYRMEX_TEST_MODE")
    os.environ.setdefault("CODOMYRMEX_TEST_MODE", "true")

    # Prevent Git from opening an editor or terminal prompt during tests
    # This prevents VS Code or Vim auto-popping up if a command requires a message check
    original_git_editor = os.environ.get("GIT_EDITOR")
    original_git_prompt = os.environ.get("GIT_TERMINAL_PROMPT")
    original_trust_ledger = os.environ.get("CODOMYRMEX_TRUST_LEDGER_PATH")
    original_hermes_db = os.environ.get("CODOMYRMEX_HERMES_SESSION_DB")
    original_hermes_home = os.environ.get("HERMES_HOME")
    os.environ["GIT_EDITOR"] = "true"
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    test_token = hashlib.sha256(request.node.nodeid.encode()).hexdigest()[:16]
    test_state = _PROCESS_TEST_STATE / test_token
    trust_ledger = test_state / "codomyrmex-trust-ledger.json"
    hermes_db = test_state / "codomyrmex-hermes-sessions.db"
    os.environ["CODOMYRMEX_TRUST_LEDGER_PATH"] = str(trust_ledger)
    os.environ["CODOMYRMEX_HERMES_SESSION_DB"] = str(hermes_db)
    os.environ["HERMES_HOME"] = str(test_state / "hermes-home")

    # Most trust tests import the module during collection, before fixtures
    # run. Redirect that already-created (but lazily unloaded) singleton too.
    trust_module = sys.modules.get("codomyrmex.agents.pai.trust_gateway")
    if trust_module is not None:
        registry = getattr(trust_module, "_registry", None)
        if registry is not None:
            registry.configure_ledger_path(trust_ledger, load_existing=False)

    client_factory_module = sys.modules.get(
        "codomyrmex.agents.hermes.mcp_tools_pkg._client"
    )
    if client_factory_module is not None:
        client_factory_module._factory_override = None

    yield

    # Cleanup after test
    if original_test_mode is not None:
        os.environ["CODOMYRMEX_TEST_MODE"] = original_test_mode
    else:
        os.environ.pop("CODOMYRMEX_TEST_MODE", None)

    if original_git_editor is not None:
        os.environ["GIT_EDITOR"] = original_git_editor
    elif "GIT_EDITOR" in os.environ:
        del os.environ["GIT_EDITOR"]

    if original_git_prompt is not None:
        os.environ["GIT_TERMINAL_PROMPT"] = original_git_prompt
    elif "GIT_TERMINAL_PROMPT" in os.environ:
        del os.environ["GIT_TERMINAL_PROMPT"]

    if original_trust_ledger is not None:
        os.environ["CODOMYRMEX_TRUST_LEDGER_PATH"] = original_trust_ledger
    else:
        os.environ.pop("CODOMYRMEX_TRUST_LEDGER_PATH", None)

    if original_hermes_db is not None:
        os.environ["CODOMYRMEX_HERMES_SESSION_DB"] = original_hermes_db
    else:
        os.environ.pop("CODOMYRMEX_HERMES_SESSION_DB", None)

    if original_hermes_home is not None:
        os.environ["HERMES_HOME"] = original_hermes_home
    else:
        os.environ.pop("HERMES_HOME", None)

    client_factory_module = sys.modules.get(
        "codomyrmex.agents.hermes.mcp_tools_pkg._client"
    )
    if client_factory_module is not None:
        client_factory_module._factory_override = None


# ===== REAL DATA FIXTURES =====
# These fixtures provide real implementations instead of mocks


@pytest.fixture
def real_logger_fixture(tmp_path):
    """Create a real logger instance with actual file output."""
    # setup_logging(force=True) would also close pytest's capture handlers.
    log_file = tmp_path / "test.log"
    root = logging.getLogger()
    previous_level = root.level
    handler = logging.FileHandler(log_file, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
    root.addHandler(handler)
    try:
        root.setLevel(logging.DEBUG)
        yield {"logger": get_logger("test_logger"), "log_file": log_file}
    finally:
        root.removeHandler(handler)
        handler.close()
        root.setLevel(previous_level)


@pytest.fixture
def real_temp_project(tmp_path):
    """Create a temporary project directory with real files."""
    project_dir = tmp_path / "test_project"
    project_dir.mkdir()

    # Create basic project structure
    (project_dir / "src").mkdir()
    (project_dir / "tests").mkdir()
    (project_dir / "docs").mkdir()

    # Create real Python files
    (project_dir / "src" / "__init__.py").write_text("")
    (project_dir / "src" / "main.py").write_text("""
def main():
    print("Hello from test project")

if __name__ == "__main__":
    main()
""")

    (project_dir / "tests" / "__init__.py").write_text("")
    (project_dir / "tests" / "test_main.py").write_text("""
from src.main import main


def test_main():
    assert callable(main)
""")

    (project_dir / "README.md").write_text(
        "# Test Project\n\nA test project for Codomyrmex testing."
    )
    (project_dir / "requirements.txt").write_text("pytest>=7.0.0\n")

    return project_dir


@pytest.fixture
def real_code_samples(tmp_path):
    """Provide actual Python code samples for testing."""
    samples = {}

    # Valid Python code
    valid_code = tmp_path / "valid_code.py"
    valid_code.write_text("""
def calculate_sum(a, b):
    \"\"\"Calculate the sum of two numbers.\"\"\"
    return a + b

class Calculator:
    \"\"\"A simple calculator class.\"\"\"
    def add(self, x, y):
        return x + y

    def multiply(self, x, y):
        return x * y
""")
    samples["valid"] = valid_code

    # Code with syntax errors
    syntax_error_code = tmp_path / "syntax_error.py"
    syntax_error_code.write_text("""
def broken_function(
    print("Missing closing parenthesis"
""")
    samples["syntax_error"] = syntax_error_code

    # Code with undefined variables
    undefined_var_code = tmp_path / "undefined_var.py"
    undefined_var_code.write_text("""
def problematic_function():
    result = undefined_variable + 1
    return result
""")
    samples["undefined_var"] = undefined_var_code

    # Code with import issues
    import_error_code = tmp_path / "import_error.py"
    import_error_code.write_text("""
print("This should not execute")
""")
    samples["import_error"] = import_error_code

    return samples


@pytest.fixture
def real_git_repo(tmp_path):
    """Create a real git repository with actual commits."""
    repo_dir = tmp_path / "test_repo"
    repo_dir.mkdir()

    # Initialize git repository
    subprocess.run(["git", "init"], cwd=repo_dir, check=True, capture_output=True)

    # Configure git
    subprocess.run(
        ["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=repo_dir, check=True
    )

    # Create initial file and commit
    readme = repo_dir / "README.md"
    readme.write_text("# Test Repository\n\nThis is a test git repository.")
    subprocess.run(["git", "add", "README.md"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=repo_dir, check=True)

    # Create a feature branch
    subprocess.run(["git", "checkout", "-b", "feature/test"], cwd=repo_dir, check=True)

    # Add another file
    main_py = repo_dir / "main.py"
    main_py.write_text("""
def main():
    print("Hello from test repo")

if __name__ == "__main__":
    main()
""")
    subprocess.run(["git", "add", "main.py"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Add main.py"], cwd=repo_dir, check=True)

    return repo_dir


@pytest.fixture
def real_env_file(tmp_path):
    """Create a temporary .env file with real configuration."""
    env_file = tmp_path / ".env"

    env_content = """# Test environment configuration
CODOMYRMEX_LOG_LEVEL=INFO
CODOMYRMEX_LOG_FILE=/tmp/test.log
CODOMYRMEX_LOG_FORMAT=%(asctime)s - %(name)s - %(levelname)s - %(message)s
CODOMYRMEX_API_KEY=test_api_key_12345
OPENAI_API_KEY=test_openai_key
ANTHROPIC_API_KEY=test_anthropic_key
"""

    env_file.write_text(env_content)
    return env_file


@pytest.fixture
def real_docker_available():
    """Check actual Docker daemon availability (not mocked)."""
    from codomyrmex.coding.sandbox.container import check_docker_available

    return check_docker_available()


@pytest.fixture
def real_subprocess_result():
    """Execute real subprocess commands in test environment."""

    def run_command(cmd, **kwargs):
        """Run a real subprocess command."""
        try:
            return subprocess.run(cmd, capture_output=True, text=True, **kwargs)
        except subprocess.SubprocessError as e:
            # Return a result-like object with error info
            class SubprocessError:
                def __init__(self, error):
                    self.returncode = 1
                    self.stdout = ""
                    self.stderr = str(error)
                    self.exception = error

            return SubprocessError(e)

    return run_command
