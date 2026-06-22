# Mortis (mortis-mutsumi-bot)

Telegram-based Agent Runtime.

## Quick Start

```bash
# Install dependencies
uv sync

# Set your bot token
export MORTIS_BOT_TOKEN=123456:ABC-DEF1234

# Run the bot
uv run mortis run

# Search messages
uv run mortis search -q "keyword"

# Replay events
uv run mortis replay --date 2026-06-18
```

## Run Tests

```bash
uv run pytest
```

## Configuration

Edit `config/default.yaml` or set `MORTIS_CONFIG` to a custom path.
Environment variables in the form `${VAR}` are resolved at load time.
