"""Tool: fetch a message and its surrounding context from SQLite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TOOL_NAME = "message_context"

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": """Fetch a Telegram message by chat_id + message_id and return surrounding context.
Use this when you need to understand what was said in a specific message that you don't have in your conversation history.
Returns the target message plus n_before messages before it and n_after messages after it (by timestamp).
If the message is not found, returns an error.""",
        "parameters": {
            "type": "object",
            "properties": {
                "chat_id": {
                    "type": "integer",
                    "description": "The Telegram chat ID where the message was sent.",
                },
                "message_id": {
                    "type": "integer",
                    "description": "The message ID to fetch.",
                },
                "n_before": {
                    "type": "integer",
                    "description": "Number of messages before the target to include (default 3, max 10).",
                    "default": 3,
                },
                "n_after": {
                    "type": "integer",
                    "description": "Number of messages after the target to include (default 3, max 10).",
                    "default": 3,
                },
            },
            "required": ["chat_id", "message_id"],
        },
    },
}


def make_message_context_executor(sqlite_path: str | Path):
    """Build an executor for message_context tool.

    The executor receives chat_id, message_id, n_before, n_after from the LLM
    and returns a formatted message context block.
    """
    async def execute(
        chat_id: int,
        message_id: int,
        n_before: int = 3,
        n_after: int = 3,
        **kwargs: Any,
    ) -> str:
        import aiosqlite

        n_before = min(max(1, n_before), 10)
        n_after = min(max(1, n_after), 10)

        db = await aiosqlite.connect(sqlite_path)
        db.row_factory = aiosqlite.Row
        try:
            # Find target message
            target_row = await db.execute_fetchall(
                """SELECT chat_id, user_id, message_id, text, date,
                          reply_to_message_id, event_type
                   FROM telegram_messages
                   WHERE chat_id = ? AND message_id = ?
                   LIMIT 1""",
                (chat_id, message_id),
            )
            if not target_row:
                return f"Message {message_id} in chat {chat_id} not found in database."

            target = dict(target_row[0])

            # Messages before
            before_rows = await db.execute_fetchall(
                """SELECT chat_id, user_id, message_id, text, date,
                          reply_to_message_id, event_type
                   FROM telegram_messages
                   WHERE chat_id = ? AND date < ?
                   ORDER BY date DESC
                   LIMIT ?""",
                (chat_id, target["date"], n_before),
            )
            messages_before = [dict(r) for r in reversed(list(before_rows))]

            # Messages after
            after_rows = await db.execute_fetchall(
                """SELECT chat_id, user_id, message_id, text, date,
                          reply_to_message_id, event_type
                   FROM telegram_messages
                   WHERE chat_id = ? AND date > ?
                   ORDER BY date ASC
                   LIMIT ?""",
                (chat_id, target["date"], n_after),
            )
            messages_after = [dict(r) for r in after_rows]
        finally:
            await db.close()

        # Format output
        lines = ["=== Message Context ==="]
        lines.append(f"[Message {message_id}]")
        lines.append(f"chat_id: {target['chat_id']}")
        lines.append(f"user_id: {target['user_id']}")
        lines.append(f"date: {target['date']}")
        if target.get("reply_to_message_id"):
            lines.append(f"reply_to: {target['reply_to_message_id']}")
        lines.append(f"text: {target['text'] or '(no text)'}")

        if messages_before:
            lines.append(f"\n--- {len(messages_before)} messages before ---")
            for m in messages_before:
                lines.append(f"[msg {m['message_id']}] {m['text'] or '(no text)'}")

        if messages_after:
            lines.append(f"\n--- {len(messages_after)} messages after ---")
            for m in messages_after:
                lines.append(f"[msg {m['message_id']}] {m['text'] or '(no text)'}")

        return "\n".join(lines)

    return execute
