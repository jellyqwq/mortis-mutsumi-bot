"""Capability base interface.

A Capability is a unit of external functionality — sending a Telegram
message, fetching a stock price, rendering a diagram. The Agent Runtime
uses Capabilities exclusively; it never calls external APIs directly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Capability(ABC):
    """Abstract capability.

    Subclasses must define `name`, `description`, and `execute`.
    """

    name: str
    description: str = ""

    @abstractmethod
    async def execute(self, **kwargs: Any) -> Any:
        """Execute the capability with the given arguments."""
        ...
