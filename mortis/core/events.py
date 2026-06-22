"""Event models for Mortis.

All Telegram updates are converted into typed Event objects before
being published on the Event Bus.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class EventType(str, Enum):
    MESSAGE_RECEIVED = "message_received"
    MESSAGE_EDITED = "message_edited"
    MESSAGE_DELETED = "message_deleted"
    CALLBACK_RECEIVED = "callback_received"
    USER_JOINED = "user_joined"
    USER_LEFT = "user_left"
    TOPIC_CREATED = "topic_created"
    TOPIC_CLOSED = "topic_closed"
    REACTION_ADDED = "reaction_added"
    REACTION_REMOVED = "reaction_removed"
    UNKNOWN = "unknown"


class Event(BaseModel):
    """Base event. All events flowing through the Event Bus are Events."""

    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    event_type: EventType
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    raw_update: dict[str, Any] = Field(default_factory=dict)

    # Common Telegram fields extracted from updates
    chat_id: int | None = None
    user_id: int | None = None
    message_id: int | None = None
    text: str | None = None
    date: int | None = None  # Unix timestamp from Telegram

    # Extra data specific to each event type
    data: dict[str, Any] = Field(default_factory=dict)


def event_from_telegram_update(update: dict[str, Any]) -> Event:
    """Parse a raw Telegram Update dict into a typed Event.

    https://core.telegram.org/bots/api#update
    """
    update_id = update.get("update_id", 0)

    # --- Message ---
    if "message" in update:
        msg = update["message"]
        chat = msg.get("chat", {})
        user = msg.get("from", {})

        base = {
            "chat_id": chat.get("id"),
            "user_id": user.get("id"),
            "message_id": msg.get("message_id"),
            "text": msg.get("text") or msg.get("caption"),
            "date": msg.get("date"),
            "data": {
                "update_id": update_id,
                "chat": chat,
                "from": user,
            },
        }

        # New chat members
        new_members = msg.get("new_chat_members", [])
        if new_members:
            base["event_type"] = EventType.USER_JOINED
            base["data"]["new_members"] = new_members
            return Event(raw_update=update, **base)

        # Left chat member
        if msg.get("left_chat_member"):
            base["event_type"] = EventType.USER_LEFT
            base["data"]["left_member"] = msg["left_chat_member"]
            return Event(raw_update=update, **base)

        # Forum topic created
        if msg.get("forum_topic_created"):
            base["event_type"] = EventType.TOPIC_CREATED
            base["data"]["topic"] = msg["forum_topic_created"]
            return Event(raw_update=update, **base)

        # Forum topic closed
        if msg.get("forum_topic_closed") is not None:
            base["event_type"] = EventType.TOPIC_CLOSED
            return Event(raw_update=update, **base)

        # Sticker message — treat emoji as text
        sticker = msg.get("sticker")
        if sticker:
            base["event_type"] = EventType.MESSAGE_RECEIVED
            base["text"] = sticker.get("emoji", "🫥")
            base["data"]["sticker"] = {
                "file_id": sticker.get("file_id"),
                "file_unique_id": sticker.get("file_unique_id"),
                "emoji": sticker.get("emoji"),
                "set_name": sticker.get("set_name"),
                "type": sticker.get("type", "regular"),
                "is_animated": sticker.get("is_animated", False),
                "is_video": sticker.get("is_video", False),
            }
            return Event(raw_update=update, **base)

        # Regular message
        base["event_type"] = EventType.MESSAGE_RECEIVED
        if msg.get("reply_to_message"):
            base["data"]["reply_to"] = msg["reply_to_message"]
        return Event(raw_update=update, **base)

    # --- Edited message ---
    if "edited_message" in update:
        msg = update["edited_message"]
        chat = msg.get("chat", {})
        user = msg.get("from", {})
        return Event(
            event_type=EventType.MESSAGE_EDITED,
            raw_update=update,
            chat_id=chat.get("id"),
            user_id=user.get("id"),
            message_id=msg.get("message_id"),
            text=msg.get("text") or msg.get("caption"),
            date=msg.get("edit_date"),
            data={
                "update_id": update_id,
                "chat": chat,
                "from": user,
            },
        )

    # --- Callback query ---
    if "callback_query" in update:
        cq = update["callback_query"]
        user = cq.get("from", {})
        msg = cq.get("message", {})
        chat = msg.get("chat", {})
        return Event(
            event_type=EventType.CALLBACK_RECEIVED,
            raw_update=update,
            chat_id=chat.get("id"),
            user_id=user.get("id"),
            message_id=msg.get("message_id"),
            data={
                "update_id": update_id,
                "callback_data": cq.get("data"),
                "callback_query_id": cq.get("id"),
                "from": user,
            },
        )

    # --- Message reaction ---
    if "message_reaction" in update:
        mr = update["message_reaction"]
        chat = mr.get("chat", {})
        user = mr.get("user", {})
        # Determine if reactions were added or removed
        old = mr.get("old_reaction", [])
        new = mr.get("new_reaction", [])
        is_added = len(new) > len(old)
        return Event(
            event_type=EventType.REACTION_ADDED if is_added else EventType.REACTION_REMOVED,
            raw_update=update,
            chat_id=chat.get("id"),
            user_id=user.get("id"),
            message_id=mr.get("message_id"),
            data={
                "update_id": update_id,
                "chat": chat,
                "user": user,
                "old_reaction": old,
                "new_reaction": new,
            },
        )

    # --- Unknown ---
    return Event(
        event_type=EventType.UNKNOWN,
        raw_update=update,
        data={"update_id": update_id},
    )
