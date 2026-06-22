"""Stream manager — debounced token flushing to Telegram editMessageText."""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


class StreamManager:
    """Buffers LLM tokens and flushes to Telegram with debounce.

    Edits are throttled to avoid hitting Telegram rate limits:
    - Flushes immediately if enough time has passed since last edit
    - Otherwise buffers and waits until finish()

    Usage:
        mgr = StreamManager(telegram_cap, chat_id, interval_ms=500)
        await mgr.start()
        async for token in llm_client.chat(messages):
            await mgr.feed(token)
        final_text = await mgr.finish()
    """

    def __init__(
        self,
        telegram: Any,
        chat_id: int,
        interval_ms: int = 500,
    ) -> None:
        self._telegram = telegram
        self._chat_id = chat_id
        self._interval = interval_ms / 1000.0
        self._buffer: list[str] = []
        self._message_id: int | None = None
        self._sent_text = ""
        self._last_edit = 0.0

    async def start(self) -> None:
        """Send the initial placeholder message."""
        result = await self._telegram.call(
            "sendMessage",
            chat_id=self._chat_id,
            text="…",
        )
        self._message_id = result["message_id"]
        self._last_edit = time.monotonic()

    async def feed(self, token: str) -> None:
        """Feed a token; flush if debounce interval has elapsed."""
        self._buffer.append(token)
        if time.monotonic() - self._last_edit >= self._interval:
            await self._do_flush()

    async def _do_flush(self) -> None:
        """Send buffered tokens to Telegram."""
        if not self._buffer:
            return
        self._sent_text += "".join(self._buffer)
        self._buffer.clear()
        self._last_edit = time.monotonic()
        try:
            await self._telegram.call(
                "editMessageText",
                chat_id=self._chat_id,
                message_id=self._message_id,
                text=self._sent_text or "…",
            )
        except Exception:
            logger.exception("Failed to edit stream message")

    async def finish(self) -> str:
        """Flush remaining tokens and return final text."""
        await self._do_flush()
        final = self._sent_text
        if not final.strip():
            try:
                await self._telegram.call(
                    "editMessageText",
                    chat_id=self._chat_id,
                    message_id=self._message_id,
                    text="…",
                )
            except Exception:
                logger.exception("Failed to set empty stream fallback")
        return final
