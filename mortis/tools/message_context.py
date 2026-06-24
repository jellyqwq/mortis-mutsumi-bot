"""Tool: fetch messages from SQLite by time range or message ID."""

from __future__ import annotations

from pathlib import Path
from typing import Any

TOOL_NAME = "message_context"

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": """Fetch messages from chat history within a time range.
Use this to retrieve messages from a specific period, e.g. "what did people talk about yesterday afternoon" or "messages from the last hour".
Conversions: 1 hour = 3600s, 1 day = 86400s, 1 week = 604800s.
Returns up to max_results messages within the range, ordered by date.""",
        "parameters": {
            "type": "object",
            "properties": {
                "chat_id": {
                    "type": "integer",
                    "description": "The Telegram chat ID. Defaults to current chat if not provided.",
                },
                "start_time": {
                    "type": "integer",
                    "description": "Start of time range as Unix timestamp (seconds since epoch). LLM determines this from natural language.",
                },
                "end_time": {
                    "type": "integer",
                    "description": "End of time range as Unix timestamp (seconds since epoch). LLM determines this from natural language.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum messages to return (default 10, max 50).",
                    "default": 10,
                },
            },
            "required": ["start_time", "end_time"],
        },
    },
}


def make_message_context_executor(sqlite_path: str | Path):
    """Build an executor for message_context tool."""

    async def execute(
        chat_id: int | None = None,
        start_time: int | None = None,
        end_time: int | None = None,
        max_results: int = 10,
        **kwargs: Any,
    ) -> str:
        import aiosqlite

        max_results = min(max(1, max_results), 50)

        if not start_time or not end_time:
            return "Error: start_time and end_time are required (Unix timestamps)."

        db = await aiosqlite.connect(sqlite_path)
        db.row_factory = aiosqlite.Row
        try:
            if chat_id is not None:
                rows = await db.execute_fetchall(
                    """SELECT chat_id, user_id, message_id, text, date,
                              reply_to_message_id, event_type
                       FROM telegram_messages
                       WHERE chat_id = ? AND date >= ? AND date <= ?
                       ORDER BY date ASC
                       LIMIT ?""",
                    (chat_id, start_time, end_time, max_results),
                )
            else:
                rows = await db.execute_fetchall(
                    """SELECT chat_id, user_id, message_id, text, date,
                              reply_to_message_id, event_type
                       FROM telegram_messages
                       WHERE date >= ? AND date <= ?
                       ORDER BY date ASC
                       LIMIT ?""",
                    (start_time, end_time, max_results),
                )
        finally:
            await db.close()

        if not rows:
            return f"No messages found in time range {start_time}–{end_time}."

        lines = [f"=== Messages ({len(rows)} found, time range {start_time}–{end_time}) ===", ""]
        for r in rows:
            msg = dict(r)
            lines.append(
                f"[msg {msg['message_id']}] chat={msg['chat_id']} "
                f"user={msg['user_id']} date={msg['date']}"
            )
            if msg.get("reply_to_message_id"):
                lines.append(f"  reply_to: {msg['reply_to_message_id']}")
            text = msg["text"] or "(no text)"
            lines.append(f"  {text}")
            lines.append("")

        return "\n".join(lines)

    return execute
