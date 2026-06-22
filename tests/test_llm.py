"""Tests for LLM integration."""

import pytest

from mortis.config import LLMConfig, load_config
from mortis.llm.context import build_messages
from mortis.llm.tools import capability_to_tool_schema


class TestLLMConfig:
    def test_defaults(self):
        cfg = LLMConfig()
        assert cfg.provider == "deepseek"
        assert cfg.model == "deepseek-v4-flash"
        assert cfg.api_base == "https://api.deepseek.com"

    def test_env_var_token(self):
        """Token with env var placeholder is treated as unconfigured."""
        cfg = LLMConfig()
        assert cfg.api_key.startswith("$")

    def test_in_mortis_config(self):
        """LLM config is part of MortisConfig."""
        import os
        os.environ["DEEPSEEK_API_KEY"] = "test-key-123"
        try:
            cfg = load_config()
            assert cfg.llm.model == "deepseek-v4-flash"
            assert cfg.llm.api_key == "test-key-123"
        finally:
            del os.environ["DEEPSEEK_API_KEY"]


class TestContextBuilder:
    def test_basic_messages(self):
        context = [
            {"user_id": 111, "text": "hello", "date": 1000},
            {"user_id": 222, "text": "hi there", "date": 1001},
        ]
        msgs = build_messages(
            system_prompt="You are a bot.",
            context=context,
            current_text="what's up",
            current_user_id=111,
        )
        assert msgs[0]["role"] == "system"
        assert msgs[0]["content"] == "You are a bot."
        assert len(msgs) == 4  # system + 2 context + 1 current
        assert msgs[-1]["role"] == "user"
        assert "what's up" in msgs[-1]["content"]

    def test_skips_duplicate_current(self):
        context = [
            {"user_id": 111, "text": "ping", "date": 1000},
        ]
        msgs = build_messages(
            system_prompt="bot",
            context=context,
            current_text="ping",
            current_user_id=111,
        )
        # "ping" appears in context, but since it matches current_text, it's skipped
        # Only system + current (context msg was skipped as duplicate)
        assert len(msgs) == 2


class TestToolSchema:
    def test_minimal_schema(self):
        class FakeCap:
            name = "search"
            description = "Search the web"

        schema = capability_to_tool_schema(FakeCap())
        assert schema["type"] == "function"
        assert schema["function"]["name"] == "search"
        assert "Search the web" in schema["function"]["description"]


class TestLLMClient:
    def test_model_name(self):
        from mortis.llm.client import LLMClient
        cfg = LLMConfig(model="test-model", api_key="sk-test")
        client = LLMClient(cfg)
        assert client.model == "test-model"
