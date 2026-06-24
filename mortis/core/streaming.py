"""Stream manager — native Telegram sendMessageDraft for smooth streaming.

Uses Bot API 9.5+ sendMessageDraft: ephemeral animated drafts with
no "edited" tag. Finalized via sendMessage. Falls back to the old
sendMessage + editMessageText path on API errors.
"""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


class StreamManager:
    """Streams LLM tokens via Telegram native draft messages.

    - sendMessageDraft: creates/updates an ephemeral draft (animated client-side)
    - On finish: sends final sendMessage to persist the message
    - Falls back to editMessageText if draft API is unavailable

    Usage:
        mgr = StreamManager(telegram_cap, chat_id)
        await mgr.start()
        async for token in llm_client.chat(messages):
            await mgr.feed(token)
        final_text = await mgr.finish()
    """

    def __init__(
        self,
        telegram: Any,
        chat_id: int,
        interval_ms: int = 300,
    ) -> None:
        self._telegram = telegram
        self._chat_id = chat_id
        self._interval = interval_ms / 1000.0
        self._buffer: list[str] = []
        self._sent_text = ""
        self._last_flush = 0.0
        self._draft_id = int(time.monotonic_ns())  # unique per stream
        self._using_draft = True  # set to False on fallback
        self._message_id: int | None = None  # for fallback edit mode

    async def start(self) -> None:
        """Send the initial draft or placeholder."""
        try:
            await self._telegram.call(
                "sendMessageDraft",
                chat_id=self._chat_id,
                draft_id=self._draft_id,
                text="",
            )
            self._last_flush = time.monotonic()
        except Exception:
            logger.debug("sendMessageDraft failed, falling back to editMessageText")
            self._using_draft = False
            result = await self._telegram.call(
                "sendMessage",
                chat_id=self._chat_id,
                text="…",
            )
            self._message_id = result["message_id"]

    async def feed(self, token: str) -> None:
        """Feed a token; flush if debounce interval has elapsed."""
        self._buffer.append(token)
        if time.monotonic() - self._last_flush >= self._interval:
            await self._flush()

    async def _flush(self) -> None:
        """Send buffered tokens via draft or edit."""
        if not self._buffer:
            return
        self._sent_text += "".join(self._buffer)
        self._buffer.clear()
        self._last_flush = time.monotonic()

        if self._using_draft:
            try:
                await self._telegram.call(
                    "sendMessageDraft",
                    chat_id=self._chat_id,
                    draft_id=self._draft_id,
                    text=self._sent_text or "",
                )
                return
            except Exception:
                logger.debug("Draft flush failed, switching to edit mode")
                self._using_draft = False

        # Fallback: editMessageText
        if self._message_id is not None:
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
        """Flush remaining tokens and finalize the message."""
        await self._flush()
        final = self._sent_text

        if self._using_draft:
            # Finalize by sending the real message
            try:
                await self._telegram.call(
                    "sendMessage",
                    chat_id=self._chat_id,
                    text=final or "…",
                    parse_mode="Markdown",
                )
            except Exception:
                logger.exception("Failed to finalize draft")
        elif self._message_id is not None and not final.strip():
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
