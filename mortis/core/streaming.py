"""Stream manager — token buffering and throttled Telegram message edits."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


class StreamManager:
    """Buffers LLM tokens and flushes to Telegram at a throttled interval.

    Usage:
        mgr = StreamManager(telegram_cap, chat_id, interval_ms=1000)
        await mgr.start()
        async for token in llm_client.chat(messages):
            await mgr.feed(token)
        final_text = await mgr.finish()
    """

    def __init__(
        self,
        telegram: Any,
        chat_id: int,
        interval_ms: int = 1000,
        reply_to_message_id: int | None = None,
    ) -> None:
        self._telegram = telegram
        self._chat_id = chat_id
        self._interval = interval_ms / 1000.0
        self._reply_to = reply_to_message_id
        self._buffer: list[str] = []
        self._message_id: int | None = None
        self._sent_text = ""
        self._flushing = False
        self._done = False

    async def start(self) -> None:
        """Send the initial placeholder message."""
        result = await self._telegram.call(
            "sendMessage",
            chat_id=self._chat_id,
            text="…",
            reply_to_message_id=self._reply_to,
        )
        self._message_id = result["message_id"]

    async def feed(self, token: str) -> None:
        """Feed a token into the buffer."""
        self._buffer.append(token)

    async def _flush(self) -> None:
        """Flush buffered tokens to Telegram."""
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
        """Flush remaining tokens and return final text."""
        self._done = True
        await self._flush()
        final = self._sent_text
        if not final.strip():
            try:
                await self._telegram.call(
                    "editMessageText",
                    chat_id=self._chat_id,
                    message_id=self._message_id,
                    text="(no response)",
                )
            except Exception:
                pass
        return final
