"""Context builder — converts L1 session context into LLM messages."""

from __future__ import annotations

from typing import Any


def build_messages(
    system_prompt: str,
    context: list[dict[str, Any]],
    current_text: str,
    chat_info: str = "",
) -> list[dict[str, Any]]:
    """Build OpenAI-format messages from session context.

    Args:
        system_prompt: The system prompt defining bot personality.
        context: L1 context — list of rich message dicts with fields:
            role, user_id, first_name, username, text, date, etc.
        current_text: The current triggering message text.
        chat_info: Dynamic session context (e.g. "Chat: private:1828471572").

    Returns:
        List of {"role": ..., "content": ...} dicts.
    """
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
    ]

    if chat_info:
        messages.append({"role": "system", "content": chat_info})

    for msg in context:
        text = msg.get("text", "")
        if not text:
            continue
        # Skip the current triggering message — added separately at the end
        if text == current_text:
            continue

        role = msg.get("role", "user")
        name = msg.get("first_name") or msg.get("username") or f"User {msg.get('user_id', '?')}"

        # Include reply context if present
        reply_info = ""
        if msg.get("reply_to_message_id"):
            reply_text = msg.get("reply_text", "")
            reply_id = msg["reply_to_message_id"]
            reply_chat = msg.get("reply_chat_id")
            if reply_text:
                if reply_chat:
                    reply_info = f" (reply to msg {reply_id} in chat {reply_chat}: {reply_text})"
                else:
                    reply_info = f" (reply to msg {reply_id}: {reply_text})"
            else:
                if reply_chat:
                    reply_info = f" (reply to msg {reply_id} in chat {reply_chat})"
                else:
                    reply_info = f" (reply to msg {reply_id})"

        if role == "assistant":
            messages.append({"role": "assistant", "content": text})
        else:
            messages.append({"role": "user", "content": f"{name}: {text}{reply_info}"})

    # Add the current message
    messages.append({"role": "user", "content": current_text})

    return messages
