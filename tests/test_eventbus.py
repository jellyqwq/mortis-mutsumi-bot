"""Tests for the EventBus."""

import asyncio

import pytest

from mortis.core.eventbus import EventBus
from mortis.core.events import Event, EventType


@pytest.mark.asyncio
async def test_publish_to_matching_subscriber():
    bus = EventBus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    bus.subscribe(handler, EventType.MESSAGE_RECEIVED)

    event = Event(event_type=EventType.MESSAGE_RECEIVED, chat_id=1)
    await bus.publish(event)

    assert len(received) == 1
    assert received[0].chat_id == 1


@pytest.mark.asyncio
async def test_wildcard_subscriber_receives_all():
    bus = EventBus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    bus.subscribe(handler)  # wildcard

    await bus.publish(Event(event_type=EventType.MESSAGE_RECEIVED))
    await bus.publish(Event(event_type=EventType.USER_JOINED))

    assert len(received) == 2


@pytest.mark.asyncio
async def test_non_matching_subscriber_ignored():
    bus = EventBus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    bus.subscribe(handler, EventType.CALLBACK_RECEIVED)

    await bus.publish(Event(event_type=EventType.MESSAGE_RECEIVED))

    assert len(received) == 0


@pytest.mark.asyncio
async def test_handler_error_does_not_propagate():
    bus = EventBus()

    async def bad_handler(event: Event) -> None:
        raise RuntimeError("boom")

    bus.subscribe(bad_handler, EventType.MESSAGE_RECEIVED)

    # Should not raise
    await bus.publish(Event(event_type=EventType.MESSAGE_RECEIVED))


@pytest.mark.asyncio
async def test_multiple_handlers_same_event():
    bus = EventBus()
    results: list[str] = []

    async def h1(event: Event) -> None:
        results.append("h1")

    async def h2(event: Event) -> None:
        results.append("h2")

    bus.subscribe(h1, EventType.MESSAGE_RECEIVED)
    bus.subscribe(h2, EventType.MESSAGE_RECEIVED)

    await bus.publish(Event(event_type=EventType.MESSAGE_RECEIVED))

    assert "h1" in results
    assert "h2" in results
