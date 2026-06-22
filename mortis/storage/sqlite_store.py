"""SQLite store with FTS5 full-text search for Telegram messages.

Stores message metadata for fast retrieval and searching.
"""

from __future__ import annotations

import logging
from pathlib import Path

import aiosqlite

from mortis.core.events import Event, EventType

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS telegram_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    user_id INTEGER,
    message_id INTEGER NOT NULL,
    topic_id INTEGER,
    text TEXT,
    date INTEGER NOT NULL,
    reply_to_message_id INTEGER,
    update_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_chat ON telegram_messages(chat_id);
CREATE INDEX IF NOT EXISTS idx_messages_date ON telegram_messages(date);
CREATE INDEX IF NOT EXISTS idx_messages_chat_date ON telegram_messages(chat_id, date);

CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
    text,
    content='telegram_messages',
    content_rowid='id'
);

-- Triggers to keep FTS in sync
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON telegram_messages BEGIN
    INSERT INTO messages_fts(rowid, text) VALUES (new.id, new.text);
END;

CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON telegram_messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text) VALUES('delete', old.id, old.text);
END;

CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON telegram_messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, text) VALUES('delete', old.id, old.text);
    INSERT INTO messages_fts(rowid, text) VALUES (new.id, new.text);
END;
"""


class SqliteStore:
    """Async SQLite store for message history with FTS5 search."""

    def __init__(self, db_path: str | Path = "data/mortis.db") -> None:
        self._db_path = Path(db_path)
        self._db: aiosqlite.Connection | None = None

    async def _ensure_db(self) -> aiosqlite.Connection:
        if self._db is None:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            self._db = await aiosqlite.connect(str(self._db_path))
            self._db.row_factory = aiosqlite.Row
            await self._db.executescript(_SCHEMA)
            await self._db.commit()
            logger.info("SQLite database initialized at %s", self._db_path)
        return self._db

    async def insert_message(self, event: Event) -> int | None:
        """Insert a message event into the store. Returns row id."""
        if event.event_type not in (
            EventType.MESSAGE_RECEIVED,
            EventType.MESSAGE_EDITED,
        ):
            return None

        db = await self._ensure_db()
        cursor = await db.execute(
            """INSERT INTO telegram_messages
               (chat_id, user_id, message_id, topic_id, text, date,
                reply_to_message_id, update_id, event_type, raw_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event.chat_id,
                event.user_id,
                event.message_id,
                event.data.get("chat", {}).get("is_forum", False) and event.data.get("message_thread_id"),
                event.text,
                event.date,
                (event.data.get("reply_to", {}) or {}).get("message_id"),
                event.data.get("update_id", 0),
                event.event_type.value,
                event.model_dump_json(),
            ),
        )
        await db.commit()
        row_id = cursor.lastrowid
        logger.debug("Message %s inserted as row %s", event.message_id, row_id)
        return row_id

    async def search(
        self,
        query: str,
        chat_id: int | None = None,
        limit: int = 20,
    ) -> list[dict]:
        """Full-text search messages.

        Args:
            query: FTS5 search query.
            chat_id: Optional chat filter.
            limit: Max results.

        Returns:
            List of message dicts with rowid, text, chat_id, user_id, date.
        """
        db = await self._ensure_db()
        if chat_id is not None:
            rows = await db.execute_fetchall(
                """SELECT m.id, m.chat_id, m.user_id, m.message_id,
                          m.text, m.date, m.event_type
                   FROM messages_fts f
                   JOIN telegram_messages m ON f.rowid = m.id
                   WHERE messages_fts MATCH ? AND m.chat_id = ?
                   ORDER BY rank
                   LIMIT ?""",
                (query, chat_id, limit),
            )
        else:
            rows = await db.execute_fetchall(
                """SELECT m.id, m.chat_id, m.user_id, m.message_id,
                          m.text, m.date, m.event_type
                   FROM messages_fts f
                   JOIN telegram_messages m ON f.rowid = m.id
                   WHERE messages_fts MATCH ?
                   ORDER BY rank
                   LIMIT ?""",
                (query, limit),
            )
        return [dict(row) for row in rows]

    async def get_recent_messages(
        self,
        chat_id: int,
        limit: int = 20,
    ) -> list[dict]:
        """Get the most recent messages for a chat."""
        db = await self._ensure_db()
        rows = await db.execute_fetchall(
            """SELECT id, chat_id, user_id, message_id, text, date, event_type
               FROM telegram_messages
               WHERE chat_id = ?
               ORDER BY date DESC
               LIMIT ?""",
            (chat_id, limit),
        )
        return [dict(row) for row in reversed(rows)]

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None
