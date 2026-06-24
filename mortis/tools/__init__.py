"""Pluggable tool system — tools are registered and exposed to the LLM.

Each tool has a name, an OpenAI function schema, and an async executor.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

ToolExecutor = Callable[..., Awaitable[str | None]]


class ToolRegistry:
    """Holds registered tools."""

    def __init__(self) -> None:
        self._tools: dict[str, dict[str, Any]] = {}

    def register(
        self,
        name: str,
        schema: dict[str, Any],
        executor: ToolExecutor,
    ) -> None:
        self._tools[name] = {"schema": schema, "executor": executor}

    def get_schemas(self) -> list[dict[str, Any]]:
        return [t["schema"] for t in self._tools.values()]

    async def execute(self, name: str, **kwargs: Any) -> str | None:
        tool = self._tools.get(name)
        if tool:
            return await tool["executor"](**kwargs)
        return None
