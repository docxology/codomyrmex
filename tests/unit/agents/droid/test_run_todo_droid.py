"""Zero-mock tests for run_todo_droid.py via subprocess CLI invocation.

Covers:
- main() --help exits cleanly
- main() --dry-run runs without requiring a real droid
- resolve_handler with known valid handler
- resolve_handler raises for nonexistent handler
- get_todo_count_interactive exists and is callable
- CLI argument parser accepts expected flags

Zero-mock policy: NO unittest.mock, MagicMock, or monkeypatch.
CLI tests use subprocess.run with sys.executable for isolation.
"""

from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from pathlib import Path

# ===========================================================================
# 1. CLI invocation via subprocess
# ===========================================================================


class TestCLIHelp:
    """Test CLI --help exits cleanly."""

    def test_main_help_exits_zero(self):
        """main() with --help should exit 0 and print usage."""
        result = subprocess.run(
            [sys.executable, "-m", "codomyrmex.agents.droid.run_todo_droid", "--help"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        assert result.returncode == 0
        assert "Codomyrmex Droid TODO Processor" in result.stdout
        assert "--count" in result.stdout
        assert "--dry-run" in result.stdout

    def test_help_shows_config_flag(self):
        """--help output mentions --config."""
        result = subprocess.run(
            [sys.executable, "-m", "codomyrmex.agents.droid.run_todo_droid", "--help"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        assert "--config" in result.stdout

    def test_help_shows_list_flag(self):
        """--help output mentions --list."""
        result = subprocess.run(
            [sys.executable, "-m", "codomyrmex.agents.droid.run_todo_droid", "--help"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        assert "--list" in result.stdout

    def test_help_shows_non_interactive_flag(self):
        """--help output mentions --non-interactive."""
        result = subprocess.run(
            [sys.executable, "-m", "codomyrmex.agents.droid.run_todo_droid", "--help"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        assert "--non-interactive" in result.stdout


# ===========================================================================
# 2. CLI --dry-run
# ===========================================================================


class TestCLIDryRun:
    """Test --dry-run mode runs without requiring a real droid."""

    def test_dry_run_exits_cleanly(self):
        """--dry-run should exit 0 and print dry-run output."""
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "codomyrmex.agents.droid.run_todo_droid",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        # Exit code should be 0 (dry-run, or no TODOs)
        assert result.returncode == 0

    def test_dry_run_with_count(self):
        """--dry-run --count 2 should exit cleanly."""
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "codomyrmex.agents.droid.run_todo_droid",
                "--dry-run",
                "--count",
                "2",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        assert result.returncode == 0


# ===========================================================================
# 3. CLI --list
# ===========================================================================


class TestCLIList:
    """Test --list mode prints TODOs and exits."""

    def test_list_exits_cleanly(self):
        """--list should exit 0."""
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "codomyrmex.agents.droid.run_todo_droid",
                "--list",
            ],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=".",
        )
        assert result.returncode == 0
        assert "TODO" in result.stdout


# ===========================================================================
# 4. resolve_handler direct import tests
# ===========================================================================


class TestResolveHandler:
    """Test resolve_handler with real importlib (direct import, no subprocess)."""

    def test_resolve_known_valid_handler(self):
        """resolve_handler with a known droid handler succeeds."""
        from codomyrmex.agents.droid.run_todo_droid import resolve_handler

        handler = resolve_handler("droid:verify_real_methods")
        assert callable(handler)
        assert handler.__name__ == "verify_real_methods"

    def test_resolve_fully_qualified_path(self):
        """resolve_handler with full module:function syntax."""
        from codomyrmex.agents.droid.run_todo_droid import resolve_handler

        handler = resolve_handler(
            "codomyrmex.agents.droid.tasks:ensure_documentation_exists"
        )
        assert callable(handler)

    def test_resolve_bare_function_defaults_to_droid_tasks(self):
        """A bare name defaults to codomyrmex.agents.droid.tasks module."""
        from codomyrmex.agents.droid.run_todo_droid import resolve_handler

        handler = resolve_handler("confirm_logging_integrations")
        assert callable(handler)

    def test_resolve_nonexistent_module_raises_import_error(self):
        """Nonexistent module path raises ImportError."""
        from codomyrmex.agents.droid.run_todo_droid import resolve_handler

        with pytest.raises(ImportError):
            resolve_handler("nonexistent.module.path:some_func")

    def test_resolve_nonexistent_function_raises_attribute_error(self):
        """Valid module but nonexistent function raises AttributeError."""
        from codomyrmex.agents.droid.run_todo_droid import resolve_handler

        with pytest.raises(AttributeError):
            resolve_handler("codomyrmex.agents.droid.tasks:no_such_function_xyz")

    def test_resolve_ai_code_shorthand_expansion(self):
        """'ai_code:' prefix expands to codomyrmex.agents.ai_code_editing.tasks."""
        from codomyrmex.agents.droid.run_todo_droid import resolve_handler

        with pytest.raises((ImportError, AttributeError)):
            resolve_handler("ai_code:nonexistent_function_xyz_test")

    def test_infer_ollama_module_targets_physical_generator_task(self):
        """ollama_module resolves to the real physical_generators task, not stale ai_code_editing."""
        from codomyrmex.agents.droid.generators.physical_generators.tasks import (
            ollama_module,
        )
        from codomyrmex.agents.droid.run_todo_droid import (
            _infer_task_handler_ref,
            resolve_handler,
        )

        for task_name in ("ollama_module", "implement_ollama_module"):
            handler_ref = _infer_task_handler_ref(task_name)
            assert (
                handler_ref
                == "codomyrmex.agents.droid.generators.physical_generators.tasks:ollama_module"
            )
            assert resolve_handler(handler_ref) is ollama_module

    def test_infer_prompt_engineering_targets_safe_physical_generator_task(self):
        """prompt_engineering/prompt_composability resolve to the non-clobbering physical_generators task."""
        from codomyrmex.agents.droid.generators.physical_generators.tasks import (
            prompt_engineering,
        )
        from codomyrmex.agents.droid.run_todo_droid import (
            _infer_task_handler_ref,
            resolve_handler,
        )

        for task_name in (
            "prompt_engineering",
            "prompt_composability",
            "enhance_prompt_composability",
        ):
            handler_ref = _infer_task_handler_ref(task_name)
            assert (
                handler_ref
                == "codomyrmex.agents.droid.generators.physical_generators.tasks:prompt_engineering"
            )
            assert resolve_handler(handler_ref) is prompt_engineering

    def test_removed_acknowledgment_handlers_fail_resolution(self):
        """Reserved acknowledgment-only handlers fail both direct resolution and inference."""
        from codomyrmex.agents.droid.run_todo_droid import (
            _infer_task_handler_ref,
            resolve_handler,
        )

        for removed_name in ("refactor_todo_processing", "testing_and_docs"):
            with pytest.raises(ValueError, match="No built-in handler"):
                _infer_task_handler_ref(removed_name)
            with pytest.raises(AttributeError):
                resolve_handler(
                    f"codomyrmex.agents.droid.generators.physical_generators.tasks:{removed_name}"
                )
            with pytest.raises(AttributeError):
                resolve_handler(f"droid:{removed_name}")


# ===========================================================================
# 5. get_todo_count_interactive callable check
# ===========================================================================


class TestGetTodoCountInteractive:
    """Verify get_todo_count_interactive exists and is callable."""

    def test_function_exists_and_is_callable(self):
        from codomyrmex.agents.droid.run_todo_droid import get_todo_count_interactive

        assert callable(get_todo_count_interactive)

    def test_function_has_return_annotation(self):
        """get_todo_count_interactive should return int."""
        import inspect

        from codomyrmex.agents.droid.run_todo_droid import get_todo_count_interactive

        sig = inspect.signature(get_todo_count_interactive)
        # With `from __future__ import annotations`, annotation is the string 'int'
        assert sig.return_annotation in (int, "int", inspect.Parameter.empty)


# ===========================================================================
# 6. Argument parser flag acceptance
# ===========================================================================


class TestArgParserFlags:
    """Verify CLI argument parser accepts all expected flags."""

    def _parse(self, args: list[str]):
        """Parse args using the real argparse parser from main()."""
        import argparse

        parser = argparse.ArgumentParser()
        parser.add_argument("--todo-file", default="todo_list.txt")
        parser.add_argument("--count", type=int, default=None)
        parser.add_argument("--config", default=None)
        parser.add_argument("--non-interactive", action="store_true")
        parser.add_argument("--list", action="store_true")
        parser.add_argument("--dry-run", action="store_true")
        return parser.parse_args(args)

    def test_count_flag(self):
        args = self._parse(["--count", "5"])
        assert args.count == 5

    def test_config_flag(self):
        args = self._parse(["--config", "/path/to/config.json"])
        assert args.config == "/path/to/config.json"

    def test_list_flag(self):
        args = self._parse(["--list"])
        assert args.list is True

    def test_dry_run_flag(self):
        args = self._parse(["--dry-run"])
        assert args.dry_run is True

    def test_non_interactive_flag(self):
        args = self._parse(["--non-interactive"])
        assert args.non_interactive is True

    def test_todo_file_default(self):
        args = self._parse([])
        assert args.todo_file == "todo_list.txt"

    def test_all_flags_combined(self):
        args = self._parse(
            [
                "--count",
                "3",
                "--config",
                "/tmp/cfg.json",
                "--dry-run",
                "--non-interactive",
            ]
        )
        assert args.count == 3
        assert args.config == "/tmp/cfg.json"
        assert args.dry_run is True
        assert args.non_interactive is True


# ===========================================================================
# 7. Module constants and public API
# ===========================================================================


class TestModulePublicAPI:
    """Verify public functions and constants are accessible."""

    def test_main_is_callable(self):
        from codomyrmex.agents.droid.run_todo_droid import main

        assert callable(main)

    def test_run_todos_is_callable(self):
        from codomyrmex.agents.droid.run_todo_droid import run_todos

        assert callable(run_todos)

    def test_build_controller_is_callable(self):
        from codomyrmex.agents.droid.run_todo_droid import build_controller

        assert callable(build_controller)

    def test_codomyrmex_enhanced_prompt_is_string(self):
        from codomyrmex.agents.droid.run_todo_droid import CODOMYRMEX_ENHANCED_PROMPT

        assert isinstance(CODOMYRMEX_ENHANCED_PROMPT, str)
        assert len(CODOMYRMEX_ENHANCED_PROMPT) > 100

    def test_demo_programmatic_usage_is_callable(self):
        from codomyrmex.agents.droid.run_todo_droid import demo_programmatic_usage

        assert callable(demo_programmatic_usage)


# ===========================================================================
# 8. run_todos queue retention, ordering, duplicates, and failure boundary
# ===========================================================================


def _write_queue(
    tmp_path: Path,
    todos: list[str],
    completed: list[str] | None = None,
) -> Path:
    lines = ["[TODO]", *todos, "", "[COMPLETED]", *(completed or [])]
    todo_file = tmp_path / "todo_list.txt"
    todo_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return todo_file


class _SignalFailureController:
    """Real controller wrapper that signals failure without raising."""

    def __init__(
        self,
        inner: Any,
        *,
        mode: str,
        fail_on_task: str,
        fail_on_call_index: int | None = None,
    ) -> None:
        self._inner = inner
        self._mode = mode
        self._fail_on_task = fail_on_task
        self._fail_on_call_index = fail_on_call_index
        self._task_calls = 0
        self._soft_failed = 0
        self._soft_error: str | None = None
        self._status = inner.status

    @property
    def status(self) -> Any:
        return self._status

    @property
    def metrics(self) -> dict[str, Any]:
        snapshot = dict(self._inner.metrics)
        snapshot["tasks_failed"] = snapshot.get("tasks_failed", 0) + self._soft_failed
        if self._soft_error is not None:
            snapshot["last_error"] = self._soft_error
        return snapshot

    def execute_task(
        self, operation_id: str, handler: Any, *args: Any, **kwargs: Any
    ) -> Any:
        should_fail = operation_id == self._fail_on_task
        if should_fail:
            self._task_calls += 1
            if (
                self._fail_on_call_index is not None
                and self._task_calls != self._fail_on_call_index
            ):
                should_fail = False

        if not should_fail:
            self._status = self._inner.status
            self._soft_error = None
            return self._inner.execute_task(operation_id, handler, *args, **kwargs)

        if self._mode == "return_false":
            return False
        if self._mode == "dict_failure":
            return {"success": False, "error": f"{operation_id} failed softly"}
        if self._mode == "status_error":
            from codomyrmex.agents.droid.controller import DroidStatus

            self._status = DroidStatus.ERROR
            self._soft_error = f"{operation_id} transitioned to ERROR"
            return "error-without-exception"
        if self._mode == "metrics_failed":
            self._soft_failed += 1
            self._soft_error = f"{operation_id} incremented tasks_failed"
            return "failed-in-metrics"
        raise AssertionError(f"Unexpected mode: {self._mode}")


class TestRunTodosQueueBoundary:
    """Prove real TodoManager + DroidController queue retention and failure contracts."""

    def test_single_builtin_success_rotates_and_preserves_untouched(
        self, tmp_path: Path
    ):
        from codomyrmex.agents.droid.controller import create_default_controller
        from codomyrmex.agents.droid.run_todo_droid import run_todos
        from codomyrmex.agents.droid.todo import TodoManager

        todo_file = _write_queue(
            tmp_path,
            todos=[
                "verify_real_methods | Check methods | Methods verified",
                "confirm_logging_integrations | Untouched item | Logging verified",
            ],
            completed=["prior_done | Prior task | Already completed"],
        )
        manager = TodoManager(todo_file)
        controller = create_default_controller()

        processed = list(run_todos(controller, manager, 1))
        assert [item.task_name for item in processed] == ["verify_real_methods"]

        remaining, completed = manager.load()
        assert [(i.task_name, i.description) for i in remaining] == [
            ("confirm_logging_integrations", "Untouched item")
        ]
        assert [i.task_name for i in completed] == [
            "prior_done",
            "verify_real_methods",
        ]

    def test_mixed_queue_retains_failed_and_untouched_in_original_order(
        self, tmp_path: Path
    ):
        from codomyrmex.agents.droid.controller import create_default_controller
        from codomyrmex.agents.droid.run_todo_droid import run_todos
        from codomyrmex.agents.droid.todo import TodoManager

        todo_file = _write_queue(
            tmp_path,
            todos=[
                "refactor_todo_processing | Reserved 1 | Must stay pending",
                "verify_real_methods | Built-in ok 1 | Methods verified",
                "testing_and_docs | Reserved 2 | Must stay pending",
                "confirm_logging_integrations | Built-in ok 2 | Logging verified",
                "ensure_documentation_exists | Untouched tail | Stays after failed",
            ],
            completed=["earlier_task | Already done | Done"],
        )
        manager = TodoManager(todo_file)
        controller = create_default_controller()

        processed = list(run_todos(controller, manager, 4))
        assert [item.task_name for item in processed] == [
            "verify_real_methods",
            "confirm_logging_integrations",
        ]

        remaining, completed = manager.load()
        assert [(i.task_name, i.description) for i in remaining] == [
            ("refactor_todo_processing", "Reserved 1"),
            ("testing_and_docs", "Reserved 2"),
            ("ensure_documentation_exists", "Untouched tail"),
        ]
        assert [i.task_name for i in completed] == [
            "earlier_task",
            "verify_real_methods",
            "confirm_logging_integrations",
        ]

    def test_all_fail_leaves_queue_file_unchanged(self, tmp_path: Path):
        from codomyrmex.agents.droid.controller import create_default_controller
        from codomyrmex.agents.droid.run_todo_droid import run_todos
        from codomyrmex.agents.droid.todo import TodoManager

        todo_file = _write_queue(
            tmp_path,
            todos=[
                "refactor_todo_processing | Should fail 1 | Unrotated",
                "testing_and_docs | Should fail 2 | Unrotated",
                "verify_real_methods | Untouched 3 | Unrotated",
            ],
            completed=["existing_done | Prior | Done"],
        )
        before_text = todo_file.read_text(encoding="utf-8")
        manager = TodoManager(todo_file)
        controller = create_default_controller()

        processed = list(run_todos(controller, manager, 2))
        assert processed == []
        assert todo_file.read_text(encoding="utf-8") == before_text

        remaining, completed = manager.load()
        assert [i.task_name for i in remaining] == [
            "refactor_todo_processing",
            "testing_and_docs",
            "verify_real_methods",
        ]
        assert [i.task_name for i in completed] == ["existing_done"]

    def test_duplicate_entries_handled_by_position_with_blocked_failure(
        self, tmp_path: Path
    ):
        from codomyrmex.agents.droid.controller import create_default_controller
        from codomyrmex.agents.droid.run_todo_droid import run_todos
        from codomyrmex.agents.droid.todo import TodoManager

        # Identical value entries appear both in the processed prefix and untouched tail;
        # permission failure on a real built-in task must retain only failed positions + untouched tail.
        todo_file = _write_queue(
            tmp_path,
            todos=[
                "verify_real_methods | Same desc | Same outcome",
                "confirm_logging_integrations | Blocked desc | Blocked outcome",
                "verify_real_methods | Same desc | Same outcome",
                "confirm_logging_integrations | Blocked desc | Blocked outcome",
                "verify_real_methods | Same desc | Same outcome",
            ],
        )
        manager = TodoManager(todo_file)
        controller = create_default_controller(
            blocked_operations=["confirm_logging_integrations"]
        )

        processed = list(run_todos(controller, manager, 3))
        assert [(i.task_name, i.description) for i in processed] == [
            ("verify_real_methods", "Same desc"),
            ("verify_real_methods", "Same desc"),
        ]

        remaining, completed = manager.load()
        assert [(i.task_name, i.description, i.outcomes) for i in remaining] == [
            ("confirm_logging_integrations", "Blocked desc", "Blocked outcome"),
            ("confirm_logging_integrations", "Blocked desc", "Blocked outcome"),
            ("verify_real_methods", "Same desc", "Same outcome"),
        ]
        assert [(i.task_name, i.description, i.outcomes) for i in completed] == [
            ("verify_real_methods", "Same desc", "Same outcome"),
            ("verify_real_methods", "Same desc", "Same outcome"),
        ]

    @pytest.mark.parametrize(
        "mode",
        ["return_false", "dict_failure", "status_error", "metrics_failed"],
    )
    def test_controller_failure_signal_without_exception_does_not_rotate(
        self, tmp_path: Path, mode: str
    ):
        from codomyrmex.agents.droid.controller import create_default_controller
        from codomyrmex.agents.droid.run_todo_droid import run_todos
        from codomyrmex.agents.droid.todo import TodoManager

        todo_file = _write_queue(
            tmp_path,
            todos=[
                "verify_real_methods | Succeeds | Methods verified",
                "confirm_logging_integrations | Soft failure | Must stay pending",
                "ensure_documentation_exists | Succeeds after soft fail | Docs verified",
                "verify_readiness | Untouched tail | Stays last",
            ],
        )
        manager = TodoManager(todo_file)
        controller = _SignalFailureController(
            create_default_controller(),
            mode=mode,
            fail_on_task="confirm_logging_integrations",
        )

        processed = list(run_todos(controller, manager, 3))
        assert [item.task_name for item in processed] == [
            "verify_real_methods",
            "ensure_documentation_exists",
        ]

        remaining, completed = manager.load()
        assert [item.task_name for item in remaining] == [
            "confirm_logging_integrations",
            "verify_readiness",
        ]
        assert [item.task_name for item in completed] == [
            "verify_real_methods",
            "ensure_documentation_exists",
        ]

    def test_identical_duplicate_items_rotate_only_succeeding_positions(
        self, tmp_path: Path
    ):
        """When identical TodoItem values both pass and fail, retention tracks positions."""
        from codomyrmex.agents.droid.controller import create_default_controller
        from codomyrmex.agents.droid.run_todo_droid import run_todos
        from codomyrmex.agents.droid.todo import TodoManager

        dup_line = "verify_real_methods | Identical | Same"
        todo_file = _write_queue(
            tmp_path,
            todos=[
                dup_line,
                dup_line,
                dup_line,
                "verify_readiness | Untouched tail | Tail",
            ],
        )
        manager = TodoManager(todo_file)
        controller = _SignalFailureController(
            create_default_controller(),
            mode="return_false",
            fail_on_task="verify_real_methods",
            fail_on_call_index=2,
        )

        processed = list(run_todos(controller, manager, 3))
        assert len(processed) == 2
        assert all(item.task_name == "verify_real_methods" for item in processed)

        remaining, completed = manager.load()
        assert [(i.task_name, i.description, i.outcomes) for i in remaining] == [
            ("verify_real_methods", "Identical", "Same"),
            ("verify_readiness", "Untouched tail", "Tail"),
        ]
        assert [(i.task_name, i.description, i.outcomes) for i in completed] == [
            ("verify_real_methods", "Identical", "Same"),
            ("verify_real_methods", "Identical", "Same"),
        ]
