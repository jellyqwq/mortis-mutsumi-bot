"""Sticker tool — send stickers matching conversation mood."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

STICKER_SCHEMA = {
    "type": "function",
    "function": {
        "name": "send_sticker",
        "description": (
            "Send a Telegram sticker that matches the current conversation mood. "
            "Use this to express emotions visually after a text reply. "
            "Choose an emoji that reflects the emotional tone: "
            "😊 for happy, 😢 for sad, 😡 for angry, 🥒 for playful/mortis, "
            "😱 for shocked, 🎉 for celebration, 💀 for dark humor."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "emoji": {
                    "type": "string",
                    "description": "A single emoji representing the mood to match stickers against",
                },
            },
            "required": ["emoji"],
        },
    },
}


def make_sticker_executor(
    telegram: Any,
    sqlite_path: str,
) -> Any:
    """Create the sticker executor closure capturing telegram and db path."""

    async def execute(emoji: str = "", **kwargs: Any) -> None:
        if not emoji:
            return
        from mortis.storage.sqlite_store import SqliteStore

        store = SqliteStore(sqlite_path)
        try:
            stickers = await store.get_stickers_by_emoji(emoji, limit=1)
            if stickers:
                sticker = stickers[0]
                await telegram.call(
                    "sendSticker",
                    chat_id=kwargs.get("chat_id"),
                    sticker=sticker["file_id"],
                )
                logger.info(
                    "STICKER SENT — emoji=%s file_id=%.30s...",
                    emoji, sticker["file_id"],
                )
            else:
                logger.info("No sticker found for emoji=%s", emoji)
        except Exception:
            logger.exception("Failed to send sticker for emoji=%s", emoji)
        finally:
            await store.close()

    return execute
