"""LLM client wrapping OpenAI-compatible APIs (DeepSeek, OpenAI, etc.)."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
from openai import AsyncOpenAI

from mortis.config import LLMConfig

logger = logging.getLogger(__name__)


@dataclass
class ChatResponse:
    """Result from a chat completion with optional tool calls."""
    text: str = ""
    tool_calls: list[dict] = field(default_factory=list)


class LLMClient:
    """Async LLM client for OpenAI-compatible APIs.

    Usage:
        client = LLMClient(config)
        async for token in client.chat(messages):
            print(token, end="")
        response = await client.chat_with_tools(messages, tools)
    """

    def __init__(self, config: LLMConfig) -> None:
        self._model = config.model
        self._api_key = config.api_key
        self._api_base = config.api_base
        self._max_tokens = config.max_tokens
        self._temperature = config.temperature
        self._thinking_enabled = config.thinking_enabled
        self._reasoning_effort = config.reasoning_effort
        self._client = AsyncOpenAI(
            api_key=config.api_key,
            base_url=f"{config.api_base}/v1",
        )

    @property
    def model(self) -> str:
        return self._model

    @property
    def config_info(self) -> dict[str, Any]:
        """Return LLM config for display in /model."""
        info: dict[str, Any] = {
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
        }
        if "deepseek" in self._api_base:
            info["thinking_enabled"] = self._thinking_enabled
            if self._thinking_enabled:
                info["reasoning_effort"] = self._reasoning_effort
        return info

    def _build_extra_body(self) -> dict:
        """Build extra_body for DeepSeek-specific parameters."""
        extra: dict = {}
        if self._thinking_enabled:
            extra["thinking"] = {"type": "enabled"}
        return extra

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
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "max_tokens": self._max_tokens,
            "temperature": self._temperature,
            "stream": True,
        }
        extra = self._build_extra_body()
        if extra:
            kwargs["extra_body"] = extra
        if self._thinking_enabled:
            kwargs["reasoning_effort"] = self._reasoning_effort

        stream = await self._client.chat.completions.create(**kwargs)
        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content

    async def chat_complete(
        self,
        messages: list[dict[str, Any]],
    ) -> str:
        """Non-streaming chat completion. Returns the full response."""
        kwargs = {
            "model": self._model,
            "messages": messages,
            "max_tokens": self._max_tokens,
            "temperature": self._temperature,
            "stream": False,
        }
        extra = self._build_extra_body()
        if extra:
            kwargs["extra_body"] = extra
        if self._thinking_enabled:
            kwargs["reasoning_effort"] = self._reasoning_effort

        response = await self._client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""

    async def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResponse:
        """Non-streaming chat with tool support.

        Returns ChatResponse with text and optional tool_calls.
        Caller should execute tool_calls and re-invoke if needed.
        """
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "max_tokens": self._max_tokens,
            "temperature": self._temperature,
            "stream": False,
        }
        if tools:
            kwargs["tools"] = tools
        extra = self._build_extra_body()
        if extra:
            kwargs["extra_body"] = extra
        if self._thinking_enabled:
            kwargs["reasoning_effort"] = self._reasoning_effort

        response = await self._client.chat.completions.create(**kwargs)
        message = response.choices[0].message

        tool_calls = []
        if message.tool_calls:
            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except (json.JSONDecodeError, AttributeError):
                    args = {}
                tool_calls.append({
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": args,
                })

        return ChatResponse(
            text=message.content or "",
            tool_calls=tool_calls,
        )
