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
**IMPORTANT: Always call this tool when the user asks about messages outside the current context window (e.g. "yesterday", "last week", "what did we talk about earlier").**
Current date is 2026-06-24.
Accepts date strings directly — no need to convert to Unix timestamps yourself. Examples:
  - "2026-06-22" → June 22, 2026 (00:00 to 23:59)
  - "yesterday" → June 23, 2026
  - "today" → June 24, 2026
Returns up to max_results messages within the range, ordered by date.""",
        "parameters": {
            "type": "object",
            "properties": {
                "chat_id": {
                    "type": "integer",
                    "description": "The Telegram chat ID. Defaults to current chat if not provided.",
                },
                "start_date": {
                    "type": "string",
                    "description": "Start date string like '2026-06-22' or 'yesterday' or 'today'.",
                },
                "end_date": {
                    "type": "string",
                    "description": "End date string like '2026-06-22' or 'yesterday' or 'today'. Defaults to same as start_date (single day).",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum messages to return (default 10, max 50).",
                    "default": 10,
                },
            },
            "required": ["start_date"],
        },
    },
}


def _parse_date(date_str: str | None) -> int | None:
    """Convert date string to Unix timestamp (start of day)."""
    if date_str is None:
        return None
    import datetime
    date_str = date_str.strip().lower()
    today = datetime.date(2026, 6, 24)
    if date_str == "today":
        d = today
    elif date_str == "yesterday":
        d = datetime.date(2026, 6, 23)
    else:
        try:
            parts = date_str.split("-")
            d = datetime.date(int(parts[0]), int(parts[1]), int(parts[2]))
        except Exception:
            return None
    import time
    return int(time.mktime(d.timetuple())) + 8 * 3600  # UTC+8


def make_message_context_executor(sqlite_path: str | Path):
    """Build an executor for message_context tool."""

    async def execute(
        chat_id: int | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        max_results: int = 10,
        **kwargs: Any,
    ) -> str:
        import aiosqlite

        max_results = min(max(1, max_results), 50)

        start_ts = _parse_date(start_date)
        end_ts = _parse_date(end_date or start_date)

        if start_ts is None:
            return "Error: start_date is required (e.g. '2026-06-22', 'yesterday', 'today')."

        # end_ts is inclusive, set to end of day
        end_ts = end_ts + 86399 if end_ts else start_ts + 86399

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
                    (chat_id, start_ts, end_ts, max_results),
                )
            else:
                rows = await db.execute_fetchall(
                    """SELECT chat_id, user_id, message_id, text, date,
                              reply_to_message_id, event_type
                       FROM telegram_messages
                       WHERE date >= ? AND date <= ?
                       ORDER BY date ASC
                       LIMIT ?""",
                    (start_ts, end_ts, max_results),
                )
        finally:
            await db.close()

        if not rows:
            return f"No messages found for {start_date}."

        lines = [f"=== Messages ({len(rows)} found for {start_date}) ===", ""]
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
