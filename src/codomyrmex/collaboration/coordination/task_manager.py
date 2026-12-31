"""Task management and scheduling for multi-agent workflows.

Provides TaskManager for task scheduling, dependency resolution,
and load balancing across agents.
"""

import asyncio
import heapq
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from codomyrmex.collaboration.agents.base import CollaborativeAgent
from codomyrmex.collaboration.exceptions import (
    TaskNotFoundError,
)
from codomyrmex.collaboration.models import Task, TaskResult, TaskStatus
from codomyrmex.collaboration.protocols import AgentState
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


class SchedulingStrategy(Enum):
    """Task scheduling strategies."""

    FIFO = "fifo"  # First-in, first-out
    PRIORITY = "priority"  # By task priority
    SHORTEST_FIRST = "shortest"  # Estimate shortest tasks first
    ROUND_ROBIN = "round_robin"  # Distribute evenly


@dataclass(order=True)
class PriorityTask:
    """Wrapper for priority queue ordering."""

    priority: int
    timestamp: float = field(compare=True)
    task: Task = field(compare=False)


class TaskQueue:
    """Priority-based task queue.

    Manages pending tasks with priority ordering and dependency tracking.
    """

    def __init__(self):
        self._heap: list[PriorityTask] = []
        self._tasks: dict[str, PriorityTask] = {}
        self._counter = 0

    def push(self, task: Task) -> None:
        """Add a task to the queue."""
        # Higher priority = lower number (so negate for max-heap behavior)
        priority = -task.priority
        self._counter += 1
        item = PriorityTask(priority, self._counter, task)
        heapq.heappush(self._heap, item)
        self._tasks[task.id] = item

    def pop(self) -> Task | None:
        """Remove and return the highest priority task."""
        while self._heap:
            item = heapq.heappop(self._heap)
            if self._tasks.get(item.task.id) is item:
                del self._tasks[item.task.id]
                return item.task
        return None

    def peek(self) -> Task | None:
        """Return the highest priority task without removing it."""
        while self._heap:
            item = self._heap[0]
            if self._tasks.get(item.task.id) is item:
                return item.task
            heapq.heappop(self._heap)
        return None

    def remove(self, task_id: str) -> bool:
        """Remove a task by ID (lazy removal)."""
        if task_id in self._tasks:
            del self._tasks[task_id]
            return True
        return False

    def get(self, task_id: str) -> Task | None:
        """Get a task by ID without removing it."""
        item = self._tasks.get(task_id)
        return item.task if item else None

    def __len__(self) -> int:
        """Return the number of items."""
        return len(self._tasks)

    def __bool__(self) -> bool:
        """Return True if this instance is truthy."""
        return bool(self._tasks)


class DependencyGraph:
    """Tracks task dependencies for workflow execution.

    Enables topological sorting and dependency resolution.
    """

    def __init__(self):
        self._dependencies: dict[
            str, set[str]
        ] = {}  # task_id -> set of dependency task_ids
        self._dependents: dict[
            str, set[str]
        ] = {}  # task_id -> set of tasks depending on it

    def __contains__(self, task_id: str) -> bool:
        """Include queued jobs temporarily set aside during dispatch."""
        return task_id in self._dependencies

    def add_task(self, task: Task) -> None:
        """Add a task and its dependencies to the graph."""
        task_id = task.id
        self._dependencies[task_id] = set(task.dependencies)

        for dep_id in task.dependencies:
            if dep_id not in self._dependents:
                self._dependents[dep_id] = set()
            self._dependents[dep_id].add(task_id)

    def remove_task(self, task_id: str) -> None:
        """Remove a task from the graph."""
        # Remove from dependencies of other tasks
        for dep_id in self._dependencies.get(task_id, set()):
            if dep_id in self._dependents:
                self._dependents[dep_id].discard(task_id)

        # Remove from dependents
        for dependent_id in self._dependents.get(task_id, set()):
            if dependent_id in self._dependencies:
                self._dependencies[dependent_id].discard(task_id)

        self._dependencies.pop(task_id, None)
        self._dependents.pop(task_id, None)

    def get_ready_tasks(self, completed: set[str]) -> list[str]:
        """Get task IDs whose dependencies are all satisfied."""
        ready = []
        for task_id, deps in self._dependencies.items():
            if deps.issubset(completed):
                ready.append(task_id)
        return ready

    def get_dependencies(self, task_id: str) -> set[str]:
        """Get dependencies of a task."""
        return self._dependencies.get(task_id, set())

    def get_dependents(self, task_id: str) -> set[str]:
        """Get tasks that depend on a task."""
        return self._dependents.get(task_id, set())

    def has_cycle(self) -> bool:
        """Check if the graph has a cycle."""
        visited = set()
        rec_stack = set()

        def dfs(task_id: str) -> bool:
            """Dfs."""
            visited.add(task_id)
            rec_stack.add(task_id)

            for dep_id in self._dependents.get(task_id, set()):
                if dep_id not in visited:
                    if dfs(dep_id):
                        return True
                elif dep_id in rec_stack:
                    return True

            rec_stack.remove(task_id)
            return False

        for task_id in self._dependencies:
            if task_id not in visited and dfs(task_id):
                return True
        return False


class TaskManager:
    """Manages task scheduling and distribution to agents.

    Provides task queuing, dependency resolution, load balancing,
    and result tracking for multi-agent workflows.

    Attributes:
        strategy: Scheduling strategy to use.
        max_concurrent: Maximum concurrent tasks per agent.

    """

    def __init__(
        self,
        strategy: SchedulingStrategy = SchedulingStrategy.PRIORITY,
        max_concurrent: int = 1,
    ):
        self._strategy = strategy
        self._max_concurrent = max_concurrent
        self._queue = TaskQueue()
        self._graph = DependencyGraph()
        self._running: dict[str, Task] = {}  # task_id -> Task
        self._completed: dict[str, TaskResult] = {}
        self._failed: dict[str, TaskResult] = {}
        self._cancelled: set[str] = set()
        self._agent_tasks: dict[str, set[str]] = {}  # agent_id -> task_ids
        self._callbacks: list[Callable[[Task, TaskResult], None]] = []
        self._workflow_waiters: set[asyncio.Future[None]] = set()

    def _notify_workflows(self) -> None:
        """Wake each dispatch pass, including one still examining the queue."""
        for waiter in self._workflow_waiters:
            if not waiter.done():
                waiter.set_result(None)

    def submit(self, task: Task) -> str:
        """Submit a task for execution, replacing any prior terminal result.

        Raises:
            ValueError: If the task ID is already queued or running.

        Returns:
            The task ID.

        """
        if task.id in self._graph:
            raise ValueError(f"Task already queued or running: {task.id}")
        self._completed.pop(task.id, None)
        self._failed.pop(task.id, None)
        self._cancelled.discard(task.id)
        task.assigned_agent_id = None
        task.status = TaskStatus.QUEUED
        self._queue.push(task)
        self._graph.add_task(task)
        self._notify_workflows()
        logger.info("Task submitted: %s (%s)", task.name, task.id)
        return task.id

    def submit_batch(self, tasks: list[Task]) -> list[str]:
        """Submit multiple tasks."""
        return [self.submit(task) for task in tasks]

    def cancel(self, task_id: str) -> bool:
        """Cancel a pending task.

        Running tasks cannot be cancelled through this method.
        """
        if task_id in self._running:
            logger.warning("Cannot cancel running task: %s", task_id)
            return False

        task = self._queue.get(task_id)
        if task:
            self._queue.remove(task_id)
            self._graph.remove_task(task_id)
            task.status = TaskStatus.CANCELLED
            self._cancelled.add(task_id)
            self._notify_workflows()
            logger.info("Task cancelled: %s", task_id)
            return True
        return False

    def get_next_task(
        self,
        agent: CollaborativeAgent,
    ) -> Task | None:
        """Get the next task for an agent to execute.

        Considers agent capabilities, current load, and dependencies.
        """
        agent_task_count = len(self._agent_tasks.get(agent.agent_id, set()))
        if agent_task_count >= self._max_concurrent:
            return None

        # Keep blocked high-priority tasks out of the heap until we have
        # examined lower-priority prerequisites and other eligible work.
        completed = list(self._completed)
        deferred = []
        try:
            for _ in range(len(self._queue)):
                task = self._queue.pop()
                if task is None:
                    break
                blocked = [
                    dep
                    for dep in task.dependencies
                    if dep in self._failed or dep in self._cancelled
                ]
                if blocked:
                    self._fail_pending(
                        task, f"Failed or cancelled dependencies: {', '.join(blocked)}"
                    )
                    # A callback may have resubmitted a completed prerequisite.
                    completed = list(self._completed)
                    continue
                if not task.is_ready(completed) or (
                    task.required_capabilities
                    and not set(task.required_capabilities).issubset(
                        agent.get_capabilities()
                    )
                ):
                    deferred.append(task)
                    continue

                task.status = TaskStatus.RUNNING
                task.assigned_agent_id = agent.agent_id
                self._running[task.id] = task
                self._agent_tasks.setdefault(agent.agent_id, set()).add(task.id)
                logger.info("Task %s assigned to %s", task.name, agent.name)
                return task
        finally:
            for waiting in deferred:
                self._queue.push(waiting)
        return None

    def _fail_pending(self, task: Task, reason: str) -> None:
        self._record_result(
            task, TaskResult(task_id=task.id, success=False, error=reason)
        )

    def complete_task(self, result: TaskResult) -> None:
        """Mark a task as completed."""
        task_id = result.task_id

        if task_id not in self._running:
            raise TaskNotFoundError(task_id)

        task = self._running.pop(task_id)

        if task.assigned_agent_id and task.assigned_agent_id in self._agent_tasks:
            self._agent_tasks[task.assigned_agent_id].discard(task_id)

        self._record_result(task, result)

    def _record_result(self, task: Task, result: TaskResult) -> None:
        """Record an executed or blocked task exactly once and notify observers."""
        task_id = task.id
        if result.success:
            task.status = TaskStatus.COMPLETED
            self._completed[task_id] = result
            logger.info("Task completed: %s", task.name)
        else:
            task.status = TaskStatus.FAILED
            self._failed[task_id] = result
            logger.warning("Task failed: %s - %s", task.name, result.error)

        self._graph.remove_task(task_id)
        self._notify_workflows()

        for callback in self._callbacks:
            try:
                callback(task, result)
            except Exception as e:
                logger.error("Callback error: %s", e)

    def get_task_status(self, task_id: str) -> TaskStatus | None:
        """Get the status of a task."""
        if task_id in self._cancelled:
            return TaskStatus.CANCELLED
        if task_id in self._completed:
            return TaskStatus.COMPLETED
        if task_id in self._failed:
            return TaskStatus.FAILED
        if task_id in self._running:
            return TaskStatus.RUNNING
        if self._queue.get(task_id):
            return TaskStatus.QUEUED
        return None

    def get_result(self, task_id: str) -> TaskResult | None:
        """Get the result of a completed or failed task."""
        return self._completed.get(task_id) or self._failed.get(task_id)

    def get_pending_count(self) -> int:
        """Get count of pending tasks."""
        return len(self._queue)

    def get_running_count(self) -> int:
        """Get count of running tasks."""
        return len(self._running)

    def get_completed_count(self) -> int:
        """Get count of completed tasks."""
        return len(self._completed)

    def get_failed_count(self) -> int:
        """Get count of failed tasks."""
        return len(self._failed)

    def add_callback(self, callback: Callable[[Task, TaskResult], None]) -> None:
        """Add a completion callback."""
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[Task, TaskResult], None]) -> None:
        """Remove a completion callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    async def run_workflow(
        self,
        agents: list[CollaborativeAgent],
        on_progress: Callable[[Task, TaskResult], None] | None = None,
    ) -> dict[str, TaskResult]:
        """Run all queued tasks as a workflow.

        Automatically assigns tasks to agents and waits for completion.
        Blocked tasks receive failed results when no agent can make progress.

        Args:
            agents: list of agents to use.
            on_progress: Optional progress callback.

        Returns:
            Dictionary mapping task IDs to results.

        """
        if on_progress:
            self.add_callback(on_progress)

        workers: dict[asyncio.Task[None], Task] = {}
        loop = asyncio.get_running_loop()
        try:
            while self._queue or self._running:
                # Register before dispatch. A synchronous failure callback can
                # submit work or change an agent's capabilities during the scan.
                changed = loop.create_future()
                self._workflow_waiters.add(changed)
                try:
                    for agent in agents:
                        if agent.state == AgentState.IDLE:
                            task = self.get_next_task(agent)
                            if task:
                                worker = asyncio.create_task(
                                    self._execute_and_complete(agent, task)
                                )
                                workers[worker] = task

                    if workers or self._running:
                        # Agents can gain capabilities or finish unrelated work
                        # without notifying this manager. Recheck eligibility
                        # only while there is another job to dispatch.
                        await asyncio.wait(
                            [changed, *workers],
                            timeout=0.1 if self._queue else None,
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        for worker in list(workers):
                            if worker.done():
                                worker.result()
                                del workers[worker]
                    elif self._queue and not changed.done():
                        # Only this pass's queue is known to be stalled. Let
                        # observers react to one result before deciding again.
                        self._fail_stalled_task()
                finally:
                    self._workflow_waiters.discard(changed)
                    changed.cancel()

            results = {}
            results.update(self._completed)
            results.update(self._failed)
            return results

        finally:
            if workers:
                for worker in workers:
                    worker.cancel()
                await asyncio.gather(*workers, return_exceptions=True)
                # A worker cancelled before its first turn never enters
                # _execute_and_complete. Only release this workflow's assignments.
                for assigned in workers.values():
                    if self._running.get(assigned.id) is assigned:
                        self.complete_task(
                            TaskResult(
                                task_id=assigned.id,
                                success=False,
                                error="Task cancelled",
                                agent_id=assigned.assigned_agent_id or "",
                            )
                        )
            if on_progress:
                self.remove_callback(on_progress)

    def _fail_stalled_task(self) -> None:
        """Report one missing prerequisite, cycle, or capability mismatch."""
        pending = self._queue.pop()
        if pending is None:
            return
        missing = [dep for dep in pending.dependencies if dep not in self._completed]
        reason = (
            f"Unresolved dependencies: {', '.join(missing)}"
            if missing
            else "No eligible agent"
        )
        self._fail_pending(pending, reason)

    async def _execute_and_complete(
        self,
        agent: CollaborativeAgent,
        task: Task,
    ) -> None:
        """Execute a task and mark it complete."""
        try:
            result = await agent.process_task(task)
        except asyncio.CancelledError:
            result = TaskResult(
                task_id=task.id,
                success=False,
                error="Task cancelled",
                agent_id=agent.agent_id,
            )
        except Exception as e:
            result = TaskResult(
                task_id=task.id,
                success=False,
                error=str(e),
                agent_id=agent.agent_id,
            )
        self.complete_task(result)


__all__ = [
    "DependencyGraph",
    "SchedulingStrategy",
    "TaskManager",
    "TaskQueue",
]
