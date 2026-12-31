"""A failed or blocked branch must not stall the remaining workflow."""

import asyncio

import pytest

from codomyrmex.collaboration.agents.worker import WorkerAgent
from codomyrmex.collaboration.coordination.task_manager import TaskManager
from codomyrmex.collaboration.models import Task, TaskStatus


async def test_failed_dependency_propagates_without_starving_independent_work():
    manager = TaskManager()
    worker = WorkerAgent()
    executed = []
    completed = []

    def process(task):
        executed.append(task.name)
        return 100 // task.metadata["divisor"]

    worker.register_handler("default", process)
    first = Task(name="first", metadata={"divisor": 0})
    second = Task(name="second", priority=10, dependencies=[first.id])
    third = Task(name="third", priority=9, dependencies=[second.id])
    independent = Task(name="independent", metadata={"divisor": 4})
    tasks = [third, second, first, independent]
    manager.submit_batch(tasks)
    async with asyncio.timeout(3):
        results = await manager.run_workflow(
            [worker], on_progress=lambda task, result: completed.append(task.id)
        )
    assert executed == ["first", "independent"]
    assert results[independent.id].output == 25
    assert not results[first.id].success
    assert first.id in (results[second.id].error or "")
    assert second.id in (results[third.id].error or "")
    assert sorted(completed) == sorted(task.id for task in tasks)
    assert manager.get_failed_count() == 3
    assert manager.get_pending_count() == manager.get_running_count() == 0


async def test_waiting_urgent_task_does_not_hide_its_prerequisite():
    manager = TaskManager()
    worker = WorkerAgent()
    order = []
    worker.register_handler("default", lambda task: order.append(task.name))
    first = Task(name="first", priority=1)
    second = Task(name="second", priority=10, dependencies=[first.id])
    manager.submit_batch([second, first])
    async with asyncio.timeout(3):
        results = await manager.run_workflow([worker])
    assert order == ["first", "second"]
    assert all(result.success for result in results.values())


@pytest.mark.parametrize(
    "scenario", ["cancelled", "missing", "cycle", "capability", "no_workers"]
)
async def test_workflow_reaches_a_terminal_result_for_blocked_tasks(scenario):
    manager = TaskManager()
    worker = WorkerAgent()
    pending = Task(name="waiting")
    if scenario == "cancelled":
        root = manager.submit(Task(name="root"))
        assert manager.cancel(root)
        pending.dependencies.append(root)
    elif scenario == "missing":
        pending.dependencies.append("missing")
    elif scenario == "cycle":
        pending.dependencies.append(pending.id)
    elif scenario == "capability":
        pending.required_capabilities.append("unavailable")
    manager.submit(pending)
    async with asyncio.timeout(3):
        results = await manager.run_workflow(
            [] if scenario == "no_workers" else [worker]
        )
    assert not results[pending.id].success
    assert results[pending.id].error
    assert manager.get_task_status(pending.id) == TaskStatus.FAILED
    assert manager.get_pending_count() == 0


async def test_failed_branch_allows_an_already_running_sibling_to_finish():
    manager = TaskManager()
    workers = [WorkerAgent(), WorkerAgent()]
    started = asyncio.Event()
    failure_recorded = asyncio.Event()
    first = Task(name="first", priority=3)
    sibling = Task(name="sibling", priority=2)
    blocked = Task(name="blocked", dependencies=[first.id])

    async def process(task):
        if task is first:
            await started.wait()
            raise ValueError("failed prerequisite")
        started.set()
        await failure_recorded.wait()
        return task.name

    def completed(task, result):
        if task is first and not result.success:
            failure_recorded.set()

    for worker in workers:
        worker.register_handler("default", process)
    manager.submit_batch([first, sibling, blocked])
    async with asyncio.timeout(3):
        results = await manager.run_workflow(workers, on_progress=completed)
    assert results[sibling.id].output == "sibling"
    assert not results[first.id].success
    assert first.id in (results[blocked.id].error or "")
    assert manager.get_pending_count() == manager.get_running_count() == 0
    assert not any(manager._agent_tasks.values())


async def test_cancelling_workflow_releases_dispatch_and_allows_another_run():
    manager = TaskManager()
    worker = WorkerAgent()
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def process(task):
        if task.name == "wait":
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()
        return task.name

    worker.register_handler("default", process)
    waiting = manager.submit(Task(name="wait"))
    async with asyncio.timeout(3):
        workflow = asyncio.create_task(manager.run_workflow([worker]))
        await started.wait()
        workflow.cancel()
        with pytest.raises(asyncio.CancelledError):
            await workflow
        assert stopped.is_set()
        assert manager.get_running_count() == 0
        assert not any(manager._agent_tasks.values())
        assert manager.get_task_status(waiting) == TaskStatus.FAILED
        next_id = manager.submit(Task(name="ready"))
        results = await manager.run_workflow([worker])
    assert results[next_id].output == "ready"


async def test_cancellation_during_dispatch_releases_an_unstarted_assignment():
    manager = TaskManager()
    cancelled = manager.submit(Task(name="cancelled"))
    assert manager.cancel(cancelled)
    first = Task(name="assigned", priority=10)
    blocked = Task(name="blocked", dependencies=[cancelled])
    manager.submit_batch([first, blocked])

    def cancel_dispatch(task, result):
        if task is blocked:
            # The first agent has an assignment but hasn't had a loop turn.
            raise asyncio.CancelledError

    async with asyncio.timeout(3):
        with pytest.raises(asyncio.CancelledError):
            await manager.run_workflow(
                [WorkerAgent(), WorkerAgent()], on_progress=cancel_dispatch
            )
    assert manager.get_running_count() == manager.get_pending_count() == 0
    assert not any(manager._agent_tasks.values())
    assert manager.get_task_status(first.id) == TaskStatus.FAILED
    assert manager.get_task_status(blocked.id) == TaskStatus.FAILED


async def test_submission_wakes_idle_worker_while_another_waits():
    manager = TaskManager()
    workers = [WorkerAgent(), WorkerAgent()]
    started = asyncio.Event()
    release = asyncio.Event()
    waiting = Task(name="waiting")
    unblock = Task(name="unblock")
    calls = []
    reported = []

    async def process(task):
        calls.append(task.id)
        if task is waiting:
            started.set()
            await release.wait()
        else:
            release.set()
        return task.name

    for worker in workers:
        worker.register_handler("default", process)
    manager.submit(waiting)
    async with asyncio.timeout(3), asyncio.TaskGroup() as group:
        workflow = group.create_task(
            manager.run_workflow(
                workers, on_progress=lambda task, result: reported.append(task.id)
            )
        )
        await started.wait()
        manager.submit(unblock)

    results = workflow.result()
    assert calls == [waiting.id, unblock.id]
    assert sorted(reported) == sorted(calls)
    assert set(results) == set(calls)
    assert results[waiting.id].success and results[unblock.id].success
    assert results[waiting.id].agent_id != results[unblock.id].agent_id
    assert manager.get_pending_count() == manager.get_running_count() == 0
    assert not any(manager._agent_tasks.values())


@pytest.mark.parametrize("change", ["new_handler", "became_idle"])
async def test_queued_work_resumes_when_agent_eligibility_changes(change):
    manager = TaskManager()
    first, second = WorkerAgent(), WorkerAgent()
    waiting = Task(name="waiting", priority=10, required_capabilities=["wait"])
    unblock = Task(name="unblock", required_capabilities=["unblock"])
    started = asyncio.Event()
    release = asyncio.Event()
    occupied = asyncio.Event()
    finish_other = asyncio.Event()
    calls = []
    reported = []

    async def wait_for_unblock(task):
        calls.append(task.id)
        started.set()
        await release.wait()
        return task.name

    def unblock_first(task):
        calls.append(task.id)
        release.set()
        return task.name

    async def other_work(task):
        occupied.set()
        await finish_other.wait()
        return task.name

    first.register_handler("wait", wait_for_unblock)
    manager.submit_batch([waiting, unblock])
    async with asyncio.timeout(3), asyncio.TaskGroup() as group:
        outside = None
        if change == "became_idle":
            second.register_handler("unblock", unblock_first)
            second.register_handler("other", other_work)
            other = Task(name="outside workflow", required_capabilities=["other"])
            outside = group.create_task(second.process_task(other))
            await occupied.wait()

        workflow = group.create_task(
            manager.run_workflow(
                [first, second],
                on_progress=lambda task, result: reported.append(task.id),
            )
        )
        await started.wait()
        assert manager.get_task_status(unblock.id) is TaskStatus.QUEUED
        # Neither of these changes calls back into the manager.
        if outside is None:
            second.register_handler("unblock", unblock_first)
        else:
            finish_other.set()
            assert (await outside).success

    results = workflow.result()
    assert calls == [waiting.id, unblock.id]
    assert sorted(reported) == sorted(calls)
    assert set(results) == set(calls)
    assert results[waiting.id].success and results[unblock.id].success
    assert results[waiting.id].agent_id == first.agent_id
    assert results[unblock.id].agent_id == second.agent_id
    assert manager.get_pending_count() == manager.get_running_count() == 0
    assert not any(manager._agent_tasks.values())
    assert not manager._workflow_waiters
    assert not manager._callbacks


async def test_failure_callback_can_submit_independent_recovery():
    manager = TaskManager()
    worker = WorkerAgent()
    prerequisite = Task(name="prerequisite")
    dependent = Task(name="dependent", dependencies=[prerequisite.id])
    recovery = Task(name="recovery")
    executed = []
    reported = []

    def process(task):
        executed.append(task.name)
        if task is prerequisite:
            raise ValueError("prerequisite failed")
        return task.name

    def completed(task, result):
        reported.append((task.name, result.success))
        if task is dependent and not result.success:
            manager.submit(recovery)

    worker.register_handler("default", process)
    manager.submit_batch([prerequisite, dependent])
    async with asyncio.timeout(3):
        results = await manager.run_workflow([worker], on_progress=completed)
    assert executed == ["prerequisite", "recovery"]
    assert reported == [
        ("prerequisite", False),
        ("dependent", False),
        ("recovery", True),
    ]
    assert set(results) == {prerequisite.id, dependent.id, recovery.id}
    assert not results[prerequisite.id].success
    assert prerequisite.id in (results[dependent.id].error or "")
    assert results[recovery.id].output == "recovery"
    assert manager.get_failed_count() == 2
    assert manager.get_pending_count() == manager.get_running_count() == 0
    assert not any(manager._agent_tasks.values())


async def test_idle_failure_callback_can_submit_higher_priority_work():
    manager = TaskManager()
    worker = WorkerAgent()
    worker.register_handler("default", lambda task: task.name)
    first = Task(name="missing", dependencies=["absent"])
    second = Task(name="blocked", required_capabilities=["missing"])
    recovery = Task(name="recovery", priority=10)

    def completed(task, result):
        if task is first:
            manager.submit(recovery)

    manager.submit_batch([first, second])
    async with asyncio.timeout(3):
        results = await manager.run_workflow([worker], on_progress=completed)
    assert results[recovery.id].output == "recovery"
    assert not results[first.id].success
    assert not results[second.id].success
    assert manager.get_pending_count() == manager.get_running_count() == 0


async def test_successful_retry_replaces_failure_before_dependent_runs():
    manager = TaskManager()
    worker = WorkerAgent()
    worker.register_handler("default", lambda task: 10 // task.metadata["divisor"])
    first = Task(name="first", metadata={"divisor": 0})
    dependent = Task(name="dependent", dependencies=[first.id], metadata={"divisor": 5})
    async with asyncio.timeout(3):
        manager.submit(first)
        assert not (await manager.run_workflow([worker]))[first.id].success
        retry = Task(name="retry", id=first.id, metadata={"divisor": 2})
        manager.submit(retry)
        assert manager.get_result(first.id) is None
        assert manager.get_task_status(first.id) is TaskStatus.QUEUED
        results = await manager.run_workflow([worker])
        assert results[first.id].output == 5
        manager.submit(dependent)
        results = await manager.run_workflow([worker])
    assert results[first.id] is manager.get_result(first.id)
    assert results[first.id].success and results[dependent.id].output == 2
    assert manager.get_failed_count() == 0
    assert manager.get_completed_count() == 2


def test_reused_id_cannot_dispatch_a_cancelled_queue_entry():
    manager = TaskManager()
    worker = WorkerAgent()
    old = Task(name="cancelled", priority=10)
    replacement = Task(name="replacement", id=old.id, priority=1)
    manager.submit(old)
    with pytest.raises(ValueError, match="already queued"):
        manager.submit(replacement)
    assert manager.cancel(old.id)
    manager.submit(replacement)
    assert manager.get_next_task(worker) is replacement
    with pytest.raises(ValueError, match="already queued or running"):
        manager.submit(old)
