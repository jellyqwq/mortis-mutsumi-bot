"""LLM client wrapping OpenAI-compatible APIs (DeepSeek, OpenAI, etc.)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx
from openai import AsyncOpenAI

from mortis.config import LLMConfig

logger = logging.getLogger(__name__)


class LLMClient:
    """Async LLM client for OpenAI-compatible APIs.

    Usage:
        client = LLMClient(config)
        async for token in client.chat(messages):
            print(token, end="")
    """

    def __init__(self, config: LLMConfig) -> None:
        self._model = config.model
        self._api_key = config.api_key
        self._api_base = config.api_base
        self._max_tokens = config.max_tokens
        self._temperature = config.temperature
        self._client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=f"{config.api_base}/v1",
        )

    @property
    def model(self) -> str:
        return self._model

    async def get_balance(self) -> str | None:
        """Query DeepSeek account balance. Returns None for non-DeepSeek providers."""
        if "deepseek" not in self._api_base:
            return None
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(
                    f"{self._api_base}/user/balance",
                    headers={
                        "Accept": "application/json",
                        "Authorization": f"Bearer {self._api_key}",
                    },
                )
                response.raise_for_status()
                data = response.json()
                if data.get("is_available"):
                    balance = data["balance_infos"][0]
                    return f"{balance['total_balance']} {balance['currency']}"
                return "unavailable"
        except Exception:
            logger.exception("Failed to query balance")
            return None

    async def list_models(self) -> list[str]:
        """List available model IDs."""
        try:
            models = await self._client.models.list()
            return [m.id for m in models.data]
        except Exception:
            logger.exception("Failed to list models")
            return []

    async def chat(
        self,
        messages: list[dict[str, Any]],
    ) -> AsyncIterator[str]:
        """Stream a chat completion, yielding text tokens.

        Args:
            messages: OpenAI-format message list.

        Yields:
            Text tokens as they arrive.
        """
        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content

    async def chat_complete(
        self,
        messages: list[dict[str, Any]],
    ) -> str:
        """Non-streaming chat completion. Returns the full response."""
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            stream=False,
        )
        return response.choices[0].message.content or ""
