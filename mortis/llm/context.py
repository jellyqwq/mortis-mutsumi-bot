"""Context builder — converts L1 session context into LLM messages."""

from __future__ import annotations

from typing import Any


def build_messages(
    system_prompt: str,
    context: list[dict[str, Any]],
    current_text: str,
    current_user_id: int,
) -> list[dict[str, Any]]:
    """Build OpenAI-format messages from session context.

    Args:
        system_prompt: The system prompt defining bot personality.
        context: L1 context — list of {user_id, text, date} dicts.
        current_text: The current triggering message text.
        current_user_id: The user who sent the triggering message.

    Returns:
        List of {"role": ..., "content": ...} dicts.
    """
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
    ]

    # Add recent context messages
    for msg in context:
        text = msg.get("text", "")
        if not text:
            continue
        # Skip the current message — it'll be added at the end
        if msg.get("text") == current_text:
            continue
        role = "user"
        messages.append({"role": role, "content": f"User {msg['user_id']}: {text}"})

    # Add the current message
    messages.append({"role": "user", "content": f"User {current_user_id}: {current_text}"})

    return messages
