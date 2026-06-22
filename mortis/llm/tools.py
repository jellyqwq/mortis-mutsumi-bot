"""Tool adapter — converts Capabilities to OpenAI function schemas.

Pluggable architecture: capabilities registered in the CapabilityRegistry
can be exposed as LLM tools. The LLM can call them, and their results are
fed back into the conversation.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def capability_to_tool_schema(cap: Any) -> dict[str, Any]:
    """Convert a Capability to an OpenAI function-calling tool schema.

    For now returns a minimal schema. Full JSON Schema generation
    can be added as capabilities define their parameter schemas.
    """
    return {
        "type": "function",
        "function": {
            "name": cap.name,
            "description": cap.description or f"Execute {cap.name}",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    }


async def execute_tool_call(
    tool_call: Any,
    registry: Any,
) -> dict[str, Any]:
    """Execute a tool call from the LLM against the capability registry.

    Args:
        tool_call: OpenAI tool_call object with .function.name and .function.arguments
        registry: CapabilityRegistry instance

    Returns:
        {"tool_call_id": ..., "role": "tool", "content": ...}
    """
    func_name = tool_call.function.name
    try:
        arguments = json.loads(tool_call.function.arguments)
    except json.JSONDecodeError:
        arguments = {}

    cap = registry.get(func_name)
    if cap is None:
        return {
            "tool_call_id": tool_call.id,
            "role": "tool",
            "content": f"Unknown capability: {func_name}",
        }

    try:
        result = await cap.execute(**arguments)
        return {
            "tool_call_id": tool_call.id,
            "role": "tool",
            "content": json.dumps(result, ensure_ascii=False),
        }
    except Exception as exc:
        logger.exception("Tool call %s failed", func_name)
        return {
            "tool_call_id": tool_call.id,
            "role": "tool",
            "content": f"Error: {exc}",
        }
