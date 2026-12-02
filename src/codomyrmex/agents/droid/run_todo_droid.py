from __future__ import annotations

import argparse
import sys
import time
from typing import TYPE_CHECKING

from codomyrmex.agents.droid.controller import (
    DroidController,
    create_default_controller,
    load_config_from_file,
)
from codomyrmex.agents.droid.todo import TodoItem, TodoManager
from codomyrmex.logging_monitoring import get_logger, setup_logging

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

# Importing this module must not configure logging; main() does that.
logger = get_logger(__name__)


"""Main entry point and utility functions

This module provides run_todo_droid functionality including:
- resolve_handler, get_todo_count_interactive, run_todos...

Usage:
    from codomyrmex.agents.droid.run_todo_droid import run_todos
"""

"""
🤖 Codomyrmex Droid TODO Processor

Run droid TODO items with configurable execution count and intelligent processing.

This version provides:
- Interactive prompt for number of TODOs to process
- Sequential processing with progress indication
- Codomyrmex-specific prompts with project context and rules
- Comprehensive error handling and metrics tracking
- Support for both interactive and command-line usage

Usage:
    # Interactive mode (prompts for count)
    python -m src.codomyrmex.agents.droid.run_todo_droid

    # Non-interactive mode (specify count)
    python -m src.codomyrmex.agents.droid.run_todo_droid --count 2

    # Programmatic usage
    from codomyrmex.agents.droid.run_todo_droid import run_todos
    from codomyrmex.exceptions import CodomyrmexError
    processed = list(run_todos(controller, manager, 3))
"""

# Enhanced prompt with Codomyrmex-specific context and rules
CODOMYRMEX_ENHANCED_PROMPT = (
    "You are operating within the Codomyrmex project - a revolutionary modular coding workspace "
    "that integrates AI capabilities with traditional development tools. Follow these core principles:\n\n"
    "🎯 **Project Context**:\n"
    "- Codomyrmex combines AI-powered code generation, static analysis, data visualization, and build orchestration\n"
    "- 15+ specialized modules work together in a unified, extensible platform\n"
    "- Built for scalability, security, and production readiness\n\n"
    "📋 **Core Principles** (from general.cursorrules):\n"
    "1. Understand Context: Consider broader project goals and module roles\n"
    "2. Modularity & Cohesion: Respect modular architecture, minimize cross-module impact\n"
    "3. Clarity & Readability: Write clear, concise, well-documented code\n"
    "4. Consistency: Follow existing coding styles and architectural patterns\n"
    "5. Functionality First: Ensure robust, purposeful code\n"
    "6. Testability: Code should be inherently testable with comprehensive tests\n"
    "7. Security: Maintain security-conscious mindset\n"
    "8. Efficiency: Balance efficiency with clarity and maintainability\n"
    "9. Documentation: Keep all documentation accurate and up-to-date\n"
    "10. User-Focus: Consider end-users (developers, AI agents, platform users)\n\n"
    "🔧 **Task-Specific Instructions**:\n"
    "- Ensure documentation is updated, logging is present, and all referenced methods exist\n"
    "- Confirm real implementations and comprehensive tests are in place\n"
    "- Follow PEP 8 for Python code and established conventions for other languages\n"
    "- Implement comprehensive error handling with informative messages\n"
    "- Use the logging_monitoring module for appropriate logging\n"
    "- Update relevant CHANGELOG.md files for significant modifications\n"
    "- Maintain security best practices throughout\n"
    "- Consider the impact of changes on other modules\n"
    "- Prioritize clarity and maintainability over premature optimization\n\n"
    "✅ **Completion Criteria**:\n"
    "- All functionality works as intended\n"
    "- Code follows project conventions and best practices\n"
    "- Documentation is accurate and complete\n"
    "- Tests pass and provide adequate coverage\n"
    "- Changes respect modular architecture\n"
    "- Security considerations are addressed\n"
    "- Performance impact is considered\n"
    "- User experience is maintained or improved"
)


_PHYSICAL_GENERATOR_TASKS_MODULE = (
    "codomyrmex.agents.droid.generators.physical_generators.tasks"
)
_TASK_PREFIXES = ("implement_", "create_", "build_", "generate_", "add_", "enhance_")
_EXPLICIT_TASK_HANDLERS: dict[str, str] = {
    "ollama_module": f"{_PHYSICAL_GENERATOR_TASKS_MODULE}:ollama_module",
    "prompt_composability": f"{_PHYSICAL_GENERATOR_TASKS_MODULE}:prompt_engineering",
    "prompt_engineering": f"{_PHYSICAL_GENERATOR_TASKS_MODULE}:prompt_engineering",
}


def resolve_handler(handler_ref: str) -> Callable:
    """Resolve a handler string to a callable function."""
    import importlib

    if ":" not in handler_ref:
        # Default to droid.tasks if no module specified
        module_name = "codomyrmex.agents.droid.tasks"
        function_name = handler_ref
    else:
        module_name, function_name = handler_ref.split(":", 1)
        # Expansion logic for short names
        if module_name == "droid":
            module_name = "codomyrmex.agents.droid.tasks"
        elif module_name == "ai_code":
            module_name = "codomyrmex.agents.ai_code_editing.tasks"

    try:
        module = importlib.import_module(module_name)
        handler = getattr(module, function_name)
    except (ImportError, AttributeError) as e:
        logger.error("Failed to resolve handler %s: %s", handler_ref, e)
        raise
    if not callable(handler):
        raise TypeError(f"Resolved handler {handler_ref!r} is not callable")
    return handler


def _infer_task_handler_ref(task_name: str) -> str:
    """Map a TODO task name to an explicit built-in handler reference."""
    base = task_name.strip()
    for prefix in _TASK_PREFIXES:
        if base.startswith(prefix):
            base = base[len(prefix) :]
            break
    candidate = base.strip().lower()

    explicit_ref = _EXPLICIT_TASK_HANDLERS.get(candidate)
    if explicit_ref is not None:
        return explicit_ref

    droid_ref = f"droid:{candidate}"
    try:
        resolve_handler(droid_ref)
    except (ImportError, AttributeError, TypeError) as e:
        logger.debug(
            "Handler resolution failed for %s via %s: %s",
            candidate,
            droid_ref,
            e,
        )
    else:
        return droid_ref

    raise ValueError(f"No built-in handler could be inferred for task '{task_name}'")


def _extract_execution_failure(
    controller: DroidController,
    result: object,
    *,
    failed_before: int,
) -> str | None:
    """Return a failure reason if controller metrics or task result signal failure."""
    metrics = getattr(controller, "metrics", None)
    if isinstance(metrics, dict):
        failed_after = metrics.get("tasks_failed")
        if isinstance(failed_after, int) and failed_after > failed_before:
            return str(metrics.get("last_error") or "Controller recorded task failure")

    status = getattr(controller, "status", None)
    status_value = getattr(status, "value", status)
    if isinstance(status_value, str) and status_value.lower() == "error":
        last_error = metrics.get("last_error") if isinstance(metrics, dict) else None
        return str(last_error or "Controller entered error status")

    if result is False:
        return "Task handler returned False"

    if isinstance(result, dict):
        if result.get("success") is False or result.get("ok") is False:
            return str(
                result.get("error")
                or result.get("message")
                or "Task handler reported failure"
            )
        raw_status = result.get("status")
        if isinstance(raw_status, str) and raw_status.lower() in {"error", "failed"}:
            return str(
                result.get("error")
                or result.get("message")
                or f"Task handler returned status '{raw_status}'"
            )
        return None

    is_success = getattr(result, "is_success", None)
    if callable(is_success):
        if not is_success():
            return str(getattr(result, "error", None) or "Task result reported failure")
        return None

    success_attr = getattr(result, "success", None)
    if success_attr is False:
        return str(getattr(result, "error", None) or "Task result reported failure")

    return None


def get_todo_count_interactive() -> int:
    """Interactively prompt user for number of TODOs to process."""
    import os

    todo_file = os.path.join(os.path.dirname(__file__), "todo_list.txt")
    todo_items, _ = TodoManager(todo_file).load()
    available_count = len(todo_items)

    if available_count == 0:
        print("🤖 No TODO items available to process.")
        return 0

    print(f"\n📋 Found {available_count} TODO item(s) available:")
    for i, item in enumerate(todo_items, 1):
        print(f"  {i}. {item.task_name}: {item.description}")

    while True:
        try:
            choice = (
                input(
                    f"\n🔢 How many TODOs would you like to process? (1-{available_count}, or 'all'): "
                )
                .strip()
                .lower()
            )

            if choice == "all":
                return available_count

            count = int(choice)
            if 1 <= count <= available_count:
                return count
            print(f"❌ Please enter a number between 1 and {available_count}")

        except ValueError:
            print("❌ Please enter a valid number or 'all'")
        except KeyboardInterrupt:
            print("\n\n👋 Operation cancelled by user.")
            sys.exit(0)


def run_todos(
    controller: DroidController, manager: TodoManager, count: int
) -> Iterable[TodoItem]:
    """Process TODO items sequentially with enhanced Codomyrmex-specific prompts and real-time statistics."""
    todo_items, completed_items = manager.load()
    if not todo_items:
        return []

    if count <= 0:
        return []
    to_process = todo_items[:count]
    untouched = todo_items[count:]
    processed: list[TodoItem] = []
    failed_items: list[TodoItem] = []

    # Enhanced startup display
    print(
        f"\n🚀 Processing {len(to_process)} TODO item(s) with Codomyrmex intelligence..."
    )
    print("=" * 70)

    start_time = time.time()
    task_times: list[float] = []
    task_status: list[str] = []

    # Progress bar setup
    bar_width = 50

    for i, item in enumerate(to_process, 1):
        task_start_time = time.time()

        # Enhanced task header
        print(f"\n⚙️  Task {i}/{len(to_process)}: {item.task_name}")
        print(f"   📝 {item.description}")

        # Progress indicator
        progress = (i - 1) / len(to_process)
        filled = int(bar_width * progress)
        bar = "█" * filled + "░" * (bar_width - filled)
        print(f"   📊 Progress: [{bar}] {progress * 100:.1f}%")

        try:
            handler_ref = _infer_task_handler_ref(item.task_name)
            print(f"   🎯 Handler: {handler_ref}")
            handler = resolve_handler(handler_ref)

            metrics_before = getattr(controller, "metrics", None)
            failed_before = (
                metrics_before.get("tasks_failed", 0)
                if isinstance(metrics_before, dict)
                and isinstance(metrics_before.get("tasks_failed"), int)
                else 0
            )

            # Execute with enhanced monitoring
            result = controller.execute_task(
                item.task_name,
                handler,
                prompt=CODOMYRMEX_ENHANCED_PROMPT,
                description=item.description,
            )
            failure_reason = _extract_execution_failure(
                controller,
                result,
                failed_before=failed_before,
            )
            if failure_reason is not None:
                raise RuntimeError(failure_reason)

            # Calculate task timing
            task_duration = time.time() - task_start_time
            task_times.append(task_duration)
            task_status.append("✅")

            # Success display with timing
            avg_time = sum(task_times) / len(task_times)
            remaining_tasks = len(to_process) - i
            eta = avg_time * remaining_tasks if remaining_tasks > 0 else 0

            print(f"   ✅ Completed in {task_duration:.3f}s ({item.task_name})")
            print(
                f"   📈 Stats: Avg: {avg_time:.3f}s | ETA: {eta:.1f}s ({remaining_tasks} tasks)"
            )

            processed.append(item)

        except (
            ImportError,
            ValueError,
            RuntimeError,
            AttributeError,
            OSError,
            TypeError,
            PermissionError,
            NotImplementedError,
        ) as e:
            failed_items.append(item)
            task_duration = time.time() - task_start_time
            task_times.append(task_duration)
            task_status.append("❌")

            print(f"   ❌ Failed in {task_duration:.3f}s ({item.task_name}): {e!s}")
            print(f"   💡 Error: {type(e).__name__}")

        # Real-time statistics display
        if i < len(to_process):  # Don't show final stats yet
            current_time = time.time() - start_time
            success_count = len([s for s in task_status if s == "✅"])
            success_rate = (
                (success_count / len(task_status)) * 100 if task_status else 0
            )

            print("\n📊 Session Progress:")
            print(f"   ⏱️  Elapsed: {current_time:.1f}s")
            print(f"   📋 Completed: {len(processed)}/{i}")
            print(f"   📊 Success Rate: {success_rate:.1f}%")

    # Final summary with comprehensive statistics
    total_time = time.time() - start_time

    if processed:
        success_count = len([s for s in task_status if s == "✅"])
        failure_count = len([s for s in task_status if s == "❌"])

        print("\n🎉 Execution Summary:")
        print("=" * 70)
        print(
            f"   ✅ Successfully processed: {success_count}/{len(to_process)} TODO(s)"
        )
        print(f"   ❌ Failed: {failure_count}/{len(to_process)} TODO(s)")
        print(f"   ⏱️  Total execution time: {total_time:.2f}s")
        print(f"   📊 Tasks per minute: {len(processed) / (total_time / 60):.1f}")

        if task_times:
            avg_task_time = sum(task_times) / len(task_times)
            min_task_time = min(task_times)
            max_task_time = max(task_times)

            print("\n📈 Task Performance:")
            print(f"   ⏱️  Average task time: {avg_task_time:.3f}s")
            print(f"   ⚡ Fastest task: {min_task_time:.3f}s")
            print(f"   🐌 Slowest task: {max_task_time:.3f}s")

        # Rotate only completed tasks; retain failed + untouched items in original order
        retained = [*failed_items, *untouched]
        manager.rotate(processed, retained, completed_items)

        # Final controller metrics
        metrics = controller.metrics
        print("\n🎮 Controller Metrics:")
        for key, value in metrics.items():
            print(f"   {key}: {value}")

    else:
        print("\n❌ No TODOs were successfully processed.")
        print(f"   ⏱️  Total execution time: {total_time:.2f}s")

    return processed


def build_controller(config_path: str | None) -> DroidController:
    """Build and initialize a DroidController."""
    if config_path:
        config = load_config_from_file(config_path)
        return DroidController(config=config)
    # Check for create_default_controller helper
    try:
        return create_default_controller()
    except NameError:
        return DroidController()  # type: ignore


def _list_todos(todo_items: list[TodoItem], completed_items: list[TodoItem]) -> None:
    """Display TODO list and exit."""
    print("📋 TODO list:")
    print("============")
    if not todo_items:
        print("No TODO items found.")
    else:
        for i, item in enumerate(todo_items, 1):
            print(f"{i}. [{item.task_name}] {item.description}")
            if item.outcomes:
                print(f"   → Outcomes: {item.outcomes}")

    if completed_items:
        print(f"\n✅ Completed ({len(completed_items)} items):")
        for item in completed_items:
            print(f"   [{item.task_name}] {item.description}")
            if item.outcomes:
                print(f"      → Outcomes: {item.outcomes}")


def _determine_count(args, todo_items: list) -> int | None:
    """Determine how many TODOs to process."""
    if args.count is not None:
        if args.count == -1:
            return len(todo_items)  # Process all
        if args.count < -1:
            print(
                f"❌ Invalid count: {args.count}. Use positive numbers or -1 for all."
            )
            return None
        return args.count
    if args.non_interactive or args.dry_run:
        return 1  # Default to 1 in non-interactive or dry-run mode
    return get_todo_count_interactive()


def _show_dry_run(count: int, todo_items: list) -> None:
    """Display dry-run information."""
    print(f"🔍 Dry run: Would process {count} TODO(s)")
    print("Items to process:")
    for i, item in enumerate(todo_items[:count], 1):
        print(f"  {i}. [{item.task_name}] {item.description}")
        if item.outcomes:
            print(f"     → Outcomes: {item.outcomes}")


def _process_todos(
    controller: DroidController, manager: TodoManager, count: int
) -> None:
    """Process TODOs and handle errors."""
    try:
        processed = list(run_todos(controller, manager, count))

        if not processed:
            print("❌ No TODO items were processed.")
        else:
            print("\n📊 Summary:")
            print(f"   ✅ Successfully processed: {len(processed)} TODO(s)")
            print(f"   📈 Controller metrics: {controller.metrics}")

    except KeyboardInterrupt:
        print("\n\n⚠️  Operation interrupted by user.")
    except (ValueError, RuntimeError, AttributeError, OSError, TypeError) as e:
        print(f"\n❌ Error during TODO processing: {e}")
    finally:
        # Always show final metrics
        try:
            if controller:
                print(f"\n📊 Final Controller Metrics: {controller.metrics}")
        except (AttributeError, KeyError, TypeError) as e:
            logger.debug("Could not retrieve final controller metrics: %s", e)
        print("👋 Droid session completed.")


def main() -> None:
    """Main entry point with interactive prompt and enhanced processing."""
    setup_logging()
    parser = argparse.ArgumentParser(
        description="🤖 Codomyrmex Droid TODO Processor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_todo_droid.py                    # Interactive mode
  python run_todo_droid.py --count 3         # Process 3 TODOs
  python run_todo_droid.py --count -1        # Process all TODOs
  python run_todo_droid.py --non-interactive # Process 1 TODO non-interactively
  python run_todo_droid.py --list            # list all TODOs without processing
        """,
    )

    parser.add_argument(
        "--todo-file",
        default="todo_list.txt",
        help="Path to todo list file (default: todo_list.txt)",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="Number of items to process (use -1 for all, skip interactive prompt)",
    )
    parser.add_argument("--config", default=None, help="Optional path to config file")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Run in non-interactive mode (process 1 TODO)",
    )
    parser.add_argument(
        "--list", action="store_true", help="list all TODOs without processing"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually doing it",
    )

    args = parser.parse_args()

    import os

    droid_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(droid_dir)

    print("🤖 Codomyrmex Droid TODO Processor")
    print("=====================================")

    # Load TODOs first to check what's available
    manager = TodoManager(args.todo_file)
    todo_items, completed_items = manager.load()

    # Handle --list option
    if args.list:
        _list_todos(todo_items, completed_items)
        return

    # Determine the count to process
    count = _determine_count(args, todo_items)
    if count is None:  # Invalid count
        return

    if count == 0 or not todo_items:
        print("👋 No TODOs to process. Exiting.")
        return

    # Handle --dry-run option
    if args.dry_run:
        _show_dry_run(count, todo_items)
        return

    # Process TODOs
    controller = build_controller(args.config)
    _process_todos(controller, manager, count)


# Example of programmatic usage
def demo_programmatic_usage():
    """Demonstrate how to use the droid system programmatically."""
    # Use the already imported modules to avoid import issues
    import os

    print("🤖 Demo: Programmatic Droid Usage")
    print("=" * 40)

    # Setup
    controller = create_default_controller()
    todo_file = os.path.join(os.path.dirname(__file__), "todo_list.txt")
    manager = TodoManager(todo_file)

    # Process 1 TODO
    print("Processing 1 TODO programmatically...")
    processed = list(run_todos(controller, manager, 1))

    print(f"✅ Processed {len(processed)} TODO(s)")
    for item in processed:
        print(f"   - {item.task_name}: {item.description}")

    return processed


if __name__ == "__main__":  # pragma: no cover
    main()
