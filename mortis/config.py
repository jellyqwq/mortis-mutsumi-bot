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


class CapabilityPermission(BaseModel):
    enabled: bool = True


class PermissionsConfig(BaseModel):
    telegram: CapabilityPermission = CapabilityPermission()
    finance: CapabilityPermission = CapabilityPermission(enabled=False)
    render: CapabilityPermission = CapabilityPermission(enabled=False)
    admin: CapabilityPermission = CapabilityPermission(enabled=False)


class CapabilitiesConfig(BaseModel):
    telegram: CapabilityPermission = CapabilityPermission()


class AgentConfig(BaseModel):
    trigger_on_mention: bool = True
    trigger_keywords: list[str] = ["mortis"]
    random_reply_rate: float = 0.0
    allowed_chats: list[int] = []
    admin_user_ids: list[int] = []
    context_size: int = 20


class LLMConfig(BaseModel):
    provider: str = "deepseek"
    model: str = "deepseek-v4-flash"
    api_key: str = "${DEEPSEEK_API_KEY}"
    api_base: str = "https://api.deepseek.com"
    system_prompt: str = "You are Mortis, a helpful assistant in a Telegram group. Keep responses concise and natural."
    max_tokens: int = 2048
    temperature: float = 0.7


class StorageConfig(BaseModel):
    data_dir: str = "data"
    jsonl_dir: str = "data/updates"
    sqlite_path: str = "data/mortis.db"


class MortisConfig(BaseModel):
    bot: BotConfig
    runtime: RuntimeConfig = RuntimeConfig()
    stream: StreamConfig = StreamConfig()
    permissions: PermissionsConfig = PermissionsConfig()
    capabilities: CapabilitiesConfig = CapabilitiesConfig()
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


def load_config(path: str | Path | None = None) -> MortisConfig:
    """Load configuration from YAML file.

    Looks for config in order:
    1. Explicit `path` argument
    2. MORTIS_CONFIG env var
    3. config/default.yaml relative to project root
    """
    if path is None:
        path = os.environ.get("MORTIS_CONFIG", "config/default.yaml")

    config_path = Path(path)
    if not config_path.is_absolute():
        # Resolve relative to current working directory
        config_path = Path.cwd() / config_path

    with open(config_path) as f:
        raw = yaml.safe_load(f)

    resolved = _resolve_env_vars(raw)

    config = MortisConfig.model_validate(resolved)
    return config
