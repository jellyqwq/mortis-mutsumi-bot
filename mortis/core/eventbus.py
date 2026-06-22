"""Async event bus — the central nervous system of Mortis.

All events flow through the EventBus. Subscribers register interest
in specific event types and are called asynchronously when matching
events are published.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import TypeAlias

from mortis.core.events import Event, EventType

logger = logging.getLogger(__name__)

Handler: TypeAlias = Callable[[Event], Awaitable[None]]


class EventBus:
    """Publish/subscribe event bus.

    Handlers are async callables that receive an Event. They are
    dispatched fire-and-forget — errors are logged but do not
    propagate to the publisher.
    """

    def __init__(self) -> None:
        self._subscribers: dict[EventType | None, list[Handler]] = defaultdict(list)
        # None key = wildcard subscribers (receive ALL events)

    def subscribe(
        self, handler: Handler, event_type: EventType | None = None
    ) -> None:
        """Register a handler.

        If event_type is None, the handler receives all events.
        """
        self._subscribers[event_type].append(handler)

    async def publish(self, event: Event) -> None:
        """Publish an event to all matching subscribers.

        Handlers are called concurrently; this returns after all
        have completed (or errored).
        """
        handlers = self._subscribers.get(event.event_type, []) + self._subscribers.get(
            None, []
        )

        if not handlers:
            return

        tasks = [
            asyncio.create_task(self._dispatch(handler, event))
            for handler in handlers
        ]
        await asyncio.gather(*tasks)

    async def _dispatch(self, handler: Handler, event: Event) -> None:
        try:
            await handler(event)
        except Exception:
            logger.exception(
                "Handler %s failed for event %s", handler.__name__, event.event_id
            )
