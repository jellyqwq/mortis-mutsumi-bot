"""Configuration system for Mortis.

Loads YAML config with ${ENV_VAR} substitution and optional env var overrides
(prefixed with MORTIS_).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel


class BotConfig(BaseModel):
    token: str
    username: str = "mortis_bot"
    api_base: str = "https://api.telegram.org"


class RuntimeConfig(BaseModel):
    polling_timeout: int = 30
    polling_delay: int = 1


class StreamConfig(BaseModel):
    enabled: bool = True
    update_interval_ms: int = 1000


class AgentConfig(BaseModel):
    trigger_on_mention: bool = True
    trigger_keywords: list[str] = ["mortis"]
    random_reply_rate: float = 0.0
    allowed_chats: list[int] = []
    admin_user_ids: list[int] = []
    context_size: int = 20
    context_dir: str = "data/contexts"


class LLMConfig(BaseModel):
    provider: str = "deepseek"
    model: str = "deepseek-v4-flash"
    api_key: str = "${DEEPSEEK_API_KEY}"
    api_base: str = "https://api.deepseek.com"
    system_prompt: str = ""
    system_prompt_files: list[str] = []
    max_tokens: int = 2048
    temperature: float = 0.7
    thinking_enabled: bool = False
    reasoning_effort: str = "high"  # "high" or "max"


def build_system_prompt(config: LLMConfig) -> str:
    """Build the full system prompt from base text and optional markdown files.

    Skips files that don't exist or are stub files (just a header comment).
    """
    parts = [config.system_prompt] if config.system_prompt else []
    for file_path in config.system_prompt_files:
        try:
            with open(file_path) as f:
                content = f.read().strip()
        except FileNotFoundError:
            continue
        # Skip stub files (just a header comment) — user hasn't filled in yet
        if content and content.count("\n") > 1:
            parts.append(content)
    return "\n\n".join(parts)


class StorageConfig(BaseModel):
    data_dir: str = "data"
    jsonl_dir: str = "data/updates"
    sqlite_path: str = "data/mortis.db"


class MortisConfig(BaseModel):
    bot: BotConfig
    runtime: RuntimeConfig = RuntimeConfig()
    stream: StreamConfig = StreamConfig()
    agent: AgentConfig = AgentConfig()
    llm: LLMConfig = LLMConfig()
    storage: StorageConfig = StorageConfig()


_ENV_VAR_RE = re.compile(r"\$\{(\w+)\}")


def _resolve_env_vars(value: Any) -> Any:
    """Recursively resolve ${VAR} patterns in config values."""
    if isinstance(value, str):
        def _replace(m: re.Match[str]) -> str:
            return os.environ.get(m.group(1), m.group(0))

        return _ENV_VAR_RE.sub(_replace, value)
    if isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_env_vars(v) for v in value]
    return value


def deep_merge(base: dict, override: dict) -> dict:
    """Deep merge two dicts. Override values replace base values.
    Lists from override replace base lists entirely (no concatenation).
    """
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: str | Path | None = None) -> MortisConfig:
    r"""Load configuration, merging env overrides on top of defaults.

    1. Always loads config/default.yaml as base
    2. If `path` is specified (or MORTIS_CONFIG env), loads it as overrides
    3. Deep-merges: override keys replace base keys recursively
    4. Resolves ${ENV_VAR} patterns
    """
    default_path = Path("config/default.yaml")

    with open(default_path) as f:
        raw = yaml.safe_load(f)

    if path is None:
        path = os.environ.get("MORTIS_CONFIG")

    if path:
        config_path = Path(path)
        if not config_path.is_absolute():
            config_path = Path.cwd() / config_path
        # Only merge if it's a different file from default
        if config_path.resolve() != default_path.resolve():
            if config_path.exists():
                with open(config_path) as f:
                    override_raw = yaml.safe_load(f)
                raw = deep_merge(raw, override_raw)
            else:
                import logging
                logging.getLogger(__name__).warning(
                    "Config file not found: %s — using defaults", config_path,
                )

    resolved = _resolve_env_vars(raw)
    config = MortisConfig.model_validate(resolved)
    return config
