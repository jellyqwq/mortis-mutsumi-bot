"""Capability registry.

All capabilities are registered here. The Agent Runtime resolves
capabilities by name through the registry.
"""

from __future__ import annotations

import logging

from mortis.capabilities.base import Capability

logger = logging.getLogger(__name__)


class CapabilityRegistry:
    """Holds all registered capabilities."""

    def __init__(self) -> None:
        self._capabilities: dict[str, Capability] = {}

    def register(self, capability: Capability) -> None:
        """Register a capability. Overwrites if name already exists."""
        self._capabilities[capability.name] = capability
        logger.info("Registered capability: %s", capability.name)

    def get(self, name: str) -> Capability | None:
        """Get a capability by name."""
        return self._capabilities.get(name)

    def list_all(self) -> list[str]:
        """List all registered capability names."""
        return list(self._capabilities.keys())
