"""Telegram Bot API capability.

Wraps the Telegram Bot API as a Capability. Uses httpx for async
HTTP calls. Supports the unified call(method, **params) pattern.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from mortis.capabilities.base import Capability

logger = logging.getLogger(__name__)

# Telegram Bot API base URL template
API_BASE = "https://api.telegram.org/bot{token}"


class TelegramCapability(Capability):
    """Capability for Telegram Bot API operations.

    Usage:
        result = await telegram.execute(
            method="sendMessage",
            chat_id=-100123,
            text="Hello",
        )
    """

    name = "telegram"
    description = "Send and manage Telegram messages"

    def __init__(self, token: str, api_base: str = API_BASE) -> None:
        self._token = token
        self._base_url = api_base.format(token=token)
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(30.0),
            )
        return self._client

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        """Call a Telegram Bot API method.

        Args:
            method: The API method name (e.g. "sendMessage").
            **kwargs: Parameters for the method.

        Returns:
            The `result` field from the API response.
        """
        method = kwargs.pop("method")
        client = await self._get_client()
        response = await client.post(f"/{method}", json=kwargs)
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            logger.error("Telegram API error: %s", data)
            raise TelegramError(data.get("error_code", 0), data.get("description", "Unknown"))
        return data["result"]

    async def call(self, method: str, **params: Any) -> dict[str, Any]:
        """Convenience wrapper — same as execute with method=."""
        return await self.execute(method=method, **params)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


class TelegramError(Exception):
    """Raised when the Telegram API returns ok=false."""

    def __init__(self, error_code: int, description: str) -> None:
        self.error_code = error_code
        self.description = description
        super().__init__(f"Telegram API error {error_code}: {description}")
