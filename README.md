# Mortis (mortis-mutsumi-bot)

Telegram-based Agent Runtime.

## Quick Start

```bash
uv sync

# Set API keys
export MORTIS_BOT_TOKEN=123456:ABC-DEF1234
export DEEPSEEK_API_KEY=sk-your-key

# Run with default config
uv run mortis run
```

## Dev / Prod

```bash
# Dev (separate bot token, data dir, system prompt)
uv run mortis --config config/dev.yaml run

# Prod
uv run mortis --config config/prod.yaml run

# Local (gitignored, store personal IDs here)
cp config/local.yaml.example config/local.yaml
# edit config/local.yaml with your chat IDs, admin IDs, etc.
uv run mortis --config config/local.yaml run
```

## Commands

| Command | Description |
|---|---|
| `/tg_id` | Show chat ID and user ID (public) |
| `/status` | Bot version, uptime, triggers |
| `/help` | List all commands |
| `/model` | Show current LLM model |
| `/capabilities` | List registered capabilities |
| `/restart` | Reload config and restart (admin) |

## Configuration

| File | Purpose |
|---|---|
| `config/default.yaml` | Shared defaults (committed, no secrets) |
| `config/dev.yaml` | Dev environment |
| `config/prod.yaml` | Production environment |
| `config/local.yaml` | Personal overrides (gitignored) |

Environment variables (`${VAR}`) are resolved at load time.

## Run Tests

```bash
uv run pytest
```
