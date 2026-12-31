"""Delivery through the asynchronous EventBus with and without a running loop."""

import asyncio

import pytest

from codomyrmex.events.core.event_bus import EventBus
from codomyrmex.events.core.event_schema import Event, EventType
from codomyrmex.events.emitters.event_emitter import EventEmitter


def _event(source):
    return Event(event_type=EventType.CUSTOM, source=source)


def test_async_bus_falls_back_to_direct_dispatch_outside_a_loop():
    bus = EventBus(enable_async=True)
    received = []
    bus.subscribe("*", received.append)
    event = _event("sync")
    try:
        bus.publish(event)
        assert received == [event]
        assert bus.events_processed == bus.events_published == 1
        assert bus.event_queue is not None and bus.event_queue.empty()
    finally:
        bus.shutdown()


async def test_mixed_publishers_drain_in_order_and_restart_when_idle():
    bus = EventBus(enable_async=True)
    received = []

    async def handle(event):
        await asyncio.sleep(0)
        received.append(("async", event.source))

    bus.subscribe("*", handle, priority=10)
    bus.subscribe("*", lambda event: received.append(("sync", event.source)))
    try:
        async with asyncio.timeout(3):
            bus.publish(_event("first"))
            await bus.publish_async(_event("second"))
            await bus.publish_async(_event("third"))
            assert bus.event_queue is not None
            await bus.event_queue.join()
        assert received == [
            (kind, source)
            for source in ("first", "second", "third")
            for kind in ("async", "sync")
        ]
        assert bus.events_published == bus.events_processed == 3
        assert bus.processing_task is None or bus.processing_task.done()
    finally:
        bus.shutdown()


async def test_nested_publish_and_handler_failure_do_not_strand_later_events():
    bus = EventBus(enable_async=True)
    received = []

    async def follow_up(event):
        if event.source == "initial":
            await bus.publish_async(_event("follow-up"))
            raise ValueError("handler failed")

    bus.subscribe("*", follow_up)
    bus.subscribe("*", lambda event: received.append(event.source))
    try:
        async with asyncio.timeout(3):
            await bus.publish_async(_event("initial"))
        assert received == ["initial", "follow-up"]
        assert bus.events_failed == 1
        assert bus.events_processed == 2
    finally:
        bus.shutdown()


async def test_shutdown_drains_events_published_before_first_loop_turn():
    bus = EventBus(enable_async=True)
    received = []
    bus.subscribe("*", received.append)
    event = _event("pending")
    bus.publish(event)
    bus.shutdown()
    assert received == [event]
    assert bus.event_queue is not None and bus.event_queue.empty()


async def test_handler_can_await_a_batch_and_independent_publishers_still_wait():
    bus = EventBus(enable_async=True)
    emitter = EventEmitter("follow-up", bus)
    delivered = []
    entered = asyncio.Event()
    release = asyncio.Event()

    async def handle(event):
        if event.source == "initial":
            await emitter.emit_batch_async(
                [{"event_type": EventType.CUSTOM, "data": {"index": i}} for i in (1, 2)]
            )
        if event.source == "follow-up" and event.data["index"] == 1:
            entered.set()
            await release.wait()
        delivered.append((event.source, event.data.get("index")))

    bus.subscribe("*", handle)
    try:
        async with asyncio.timeout(3):
            bus.publish(_event("initial"))
            await entered.wait()
            independent = asyncio.create_task(bus.publish_async(_event("independent")))
            await asyncio.sleep(0)
            assert not independent.done()
            release.set()
            await independent
            assert bus.event_queue is not None
            await bus.event_queue.join()
            await bus.publish_async(_event("later"))
            await bus.event_queue.join()
        assert delivered == [
            ("initial", None),
            ("follow-up", 1),
            ("follow-up", 2),
            ("independent", None),
            ("later", None),
        ]
        assert bus.events_failed == 0
        assert bus.events_published == bus.events_processed == 5
    finally:
        release.set()
        bus.shutdown()


async def test_cancelled_handler_future_does_not_cancel_the_consumer():
    bus = EventBus(enable_async=True)
    received = []

    async def handle(event):
        if event.source == "first":
            future = asyncio.get_running_loop().create_future()
            future.cancel()
            await future

    bus.subscribe("*", handle, priority=10)
    bus.subscribe("*", lambda event: received.append(event.source))
    try:
        async with asyncio.timeout(3):
            bus.publish(_event("first"))
            bus.publish(_event("second"))
            assert bus.event_queue is not None
            await bus.event_queue.join()
        assert received == ["first", "second"]
        assert bus.events_failed == 1
        assert bus.events_processed == 2
    finally:
        bus.shutdown()


async def test_cancelling_the_consumer_propagates_and_balances_queue_accounting():
    bus = EventBus(enable_async=True)
    entered = asyncio.Event()

    async def wait_for_cancellation(event):
        entered.set()
        await asyncio.Event().wait()

    bus.subscribe("*", wait_for_cancellation)
    try:
        async with asyncio.timeout(3):
            bus.publish(_event("stop"))
            await entered.wait()
            consumer = bus.processing_task
            assert consumer is not None
            consumer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await consumer
            assert bus.event_queue is not None
            await bus.event_queue.join()
        assert bus.processing_task is None
        assert bus.events_failed == 0
    finally:
        bus.shutdown()
