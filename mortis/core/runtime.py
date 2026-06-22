"""Telegram long-polling runtime.

Fetches updates from the Telegram Bot API, converts them to Events,
and publishes them to the Event Bus.
"""

from __future__ import annotations

import asyncio
import logging

import httpx

from mortis.core.eventbus import EventBus
from mortis.core.events import event_from_telegram_update

logger = logging.getLogger(__name__)


class TelegramRuntime:
    """Long-polling runtime for Telegram updates.

    Calls getUpdates in a loop, converts each update to an Event,
    and publishes it to the EventBus.
    """

    def __init__(
        self,
        token: str,
        event_bus: EventBus,
        *,
        api_base: str = "https://api.telegram.org",
        polling_timeout: int = 30,
        polling_delay: int = 1,
    ) -> None:
        self._token = token
        self._event_bus = event_bus
        self._base_url = f"{api_base}/bot{token}"
        self._polling_timeout = polling_timeout
        self._polling_delay = polling_delay
        self._client: httpx.AsyncClient | None = None
        self._running = False
        self._offset = 0

    @property
    def offset(self) -> int:
        """Current update_id offset (last processed + 1)."""
        return self._offset

    @offset.setter
    def offset(self, value: int) -> None:
        self._offset = value

    async def start(self) -> None:
        """Start the long-polling loop. Runs until stop() is called."""
        self._running = True
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(self._polling_timeout + 10))
        logger.info("Telegram runtime starting (polling_timeout=%ds)", self._polling_timeout)

        backoff = 1.0

        while self._running:
            try:
                updates = await self._get_updates()
                backoff = 1.0  # Reset on success

                for update in updates:
                    event = event_from_telegram_update(update)
                    await self._event_bus.publish(event)
                    self._offset = update["update_id"] + 1

            except asyncio.CancelledError:
                logger.info("Polling loop cancelled")
                break
            except httpx.HTTPError as e:
                logger.error("HTTP error fetching updates: %s", e)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)
            except Exception:
                logger.exception("Unexpected error in polling loop")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

        if self._client:
            await self._client.aclose()
            self._client = None
        logger.info("Telegram runtime stopped")

    async def stop(self) -> None:
        """Stop the polling loop. Closes the HTTP client to unblock any
        in-flight long-polling request immediately."""
        self._running = False
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                logger.exception("Error closing HTTP client")
            self._client = None

    async def _get_updates(self) -> list[dict]:
        """Fetch pending updates from Telegram."""
        assert self._client is not None
        response = await self._client.post(
            f"{self._base_url}/getUpdates",
            json={
                "offset": self._offset,
                "timeout": self._polling_timeout,
                "allowed_updates": [
                    "message",
                    "edited_message",
                    "callback_query",
                    "message_reaction",
                    "my_chat_member",
                ],
            },
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            logger.error("getUpdates error: %s", data)
            return []
        return data.get("result", [])
