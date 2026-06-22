"""Context builder — converts L1 session context into LLM messages."""

from __future__ import annotations

from typing import Any


def build_messages(
    system_prompt: str,
    context: list[dict[str, Any]],
    current_text: str,
) -> list[dict[str, Any]]:
    """Build OpenAI-format messages from session context.

    Args:
        system_prompt: The system prompt defining bot personality.
        context: L1 context — list of rich message dicts with fields:
            role, user_id, first_name, username, text, date, etc.
        current_text: The current triggering message text.

    Returns:
        List of {"role": ..., "content": ...} dicts.
    """
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
    ]

    for msg in context:
        text = msg.get("text", "")
        if not text:
            continue
        # Skip the current triggering message — added separately at the end
        if text == current_text:
            continue

        role = msg.get("role", "user")
        name = msg.get("first_name") or msg.get("username") or f"User {msg.get('user_id', '?')}"

        if role == "assistant":
            messages.append({"role": "assistant", "content": text})
        else:
            messages.append({"role": "user", "content": f"{name}: {text}"})

    # Add the current message
    messages.append({"role": "user", "content": current_text})

    return messages
