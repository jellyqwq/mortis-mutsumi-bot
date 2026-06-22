"""Stream manager — periodic token flushing to Telegram editMessage."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


class StreamManager:
    """Buffers LLM tokens and flushes to Telegram on a timer.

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
        self._flush_task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        """Send the initial placeholder and start periodic flushing."""
        result = await self._telegram.call(
            "sendMessage",
            chat_id=self._chat_id,
            text="…",
        )
        self._message_id = result["message_id"]
        self._running = True
        self._flush_task = asyncio.create_task(self._periodic_flush())

    async def feed(self, token: str) -> None:
        """Feed a token into the buffer."""
        self._buffer.append(token)

    async def _periodic_flush(self) -> None:
        """Flush buffered tokens every interval_ms."""
        while self._running:
            await asyncio.sleep(self._interval)
            if self._buffer:
                await self._do_flush()

    async def _do_flush(self) -> None:
        """Send buffered tokens to Telegram."""
        if not self._buffer:
            return
        self._sent_text += "".join(self._buffer)
        self._buffer.clear()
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
        """Stop periodic flush, send remaining tokens, return final text."""
        self._running = False
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass

        # Final flush of remaining tokens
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
