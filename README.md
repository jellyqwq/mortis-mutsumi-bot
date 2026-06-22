# Mortis (mortis-mutsumi-bot)

Telegram-based Agent Runtime.  
Not a bot — an agent runtime that lives in Telegram.

## Quick Start

```bash
uv sync

# Set API keys
export MORTIS_BOT_TOKEN=123456:ABC-DEF1234
export DEEPSEEK_API_KEY=sk-your-key

# Run
uv run mortis run
```

## Dev / Prod

```bash
uv run mortis --config config/dev.yaml run
uv run mortis --config config/prod.yaml run
uv run mortis --config config/local.yaml run   # personal, gitignored
```

## Commands

| Command | Access | Description |
|---|---|---|
| `/tg_id` | Public | Show chat ID and user ID |
| `/new` | Public | Clear current chat context |
| `/status` | Admin | Bot version, uptime, triggers |
| `/help` | Admin | List all commands |
| `/model` | Admin | LLM model, balance, available models |
| `/capabilities` | Admin | List registered capabilities |
| `/restart` | Admin | Reload config and restart |

## Project Structure

```
mortis-mutsumi-bot/
├── mortis/                        # Application package
│   ├── __init__.py
│   ├── config.py                  # Pydantic config models + YAML loader
│   ├── main.py                    # CLI entry point (click)
│   ├── core/
│   │   ├── eventbus.py            # Async pub/sub event bus
│   │   ├── events.py              # Event models + Telegram update parser
│   │   ├── runtime.py             # Telegram long-polling runtime
│   │   └── streaming.py           # Token streaming → Telegram editMessage
│   ├── agent/
│   │   └── runtime.py             # Sessions, triggers, commands, LLM dispatch
│   ├── capabilities/
│   │   ├── base.py                # Capability abstract interface
│   │   ├── registry.py            # Capability registry
│   │   └── telegram.py            # Telegram Bot API capability
│   ├── llm/
│   │   ├── client.py              # Async LLM client (OpenAI-compatible)
│   │   ├── context.py             # L1 context → OpenAI messages
│   │   └── tools.py               # Capability → OpenAI function schema
│   └── storage/
│       ├── jsonl_store.py         # JSONL fact store (append-only)
│       └── sqlite_store.py        # SQLite + FTS5 full-text search
├── config/
│   ├── default.yaml               # Shared defaults (committed)
│   ├── dev.yaml                   # Dev environment
│   ├── prod.yaml                  # Production environment
│   ├── local.yaml                 # Personal config (gitignored)
│   └── workspace/
│       ├── agent.md               # Behavior rules, execution contract
│       ├── soul.md                # Personality definitions
│       ├── user.md                # User profile
│       └── tools.md               # Available capabilities
├── tests/
│   ├── test_eventbus.py
│   ├── test_integration.py
│   ├── test_llm.py
│   └── test_runtime.py
├── pyproject.toml
├── TODO.md                        # Architecture design doc
└── README.md
```

## Data Flow

```
Telegram Update → Event (Pydantic) → EventBus ─┬→ JSONL Store (permanent)
                                                 ├→ SQLite Store (FTS5)
                                                 └→ Agent Runtime
                                                       ↓
                                                  Trigger? (mention/keyword/random)
                                                       ↓
                                                  Build context + workspace/*.md
                                                       ↓
                                                  LLM (DeepSeek) → stream reply
```

## Configuration

| File | Purpose |
|---|---|
| `config/default.yaml` | Shared defaults (committed, no secrets) |
| `config/dev.yaml` | Dev environment |
| `config/prod.yaml` | Production environment |
| `config/local.yaml` | Personal overrides (gitignored) |
| `config/workspace/*.md` | Agent personality & behavior (committed) |

Environment variables (`${VAR}`) are resolved at load time.

## Personality

Edit files in `config/workspace/` to shape the agent's behavior:

| File | Purpose |
|---|---|
| `agent.md` | Execution contract — how to read context, decide, respond |
| `soul.md` | Personality pool — 6 Mortis personas with tone rules |
| `user.md` | User profile — who the bot is talking to |
| `tools.md` | Available tools and capabilities |

Changes take effect after `/restart`. The `/new` command clears
per-chat context without reloading personality.

## Run Tests

```bash
uv run pytest
```

## Changelog

### 2026-06-22
- **LLM**: DeepSeek V4 Flash integration with streaming replies
- **Personality**: nanobot-style workspace markdown files (agent/soul/user/tools)
- **Commands**: `/tg_id`, `/new`, `/model`, `/restart`, `/status`, `/help`, `/capabilities`
- **Context**: Per-chat persistence with JSONL, survives restarts
- **Admin**: User-level access control for restricted commands
- **Config**: Multi-environment (dev/prod/local) with env var substitution
- **Storage**: JSONL event store + SQLite FTS5 full-text search
- **Streaming**: Token-by-token Telegram message editing

## TODO

See [TODO.md](TODO.md) for the full architecture roadmap (V1/V2 scope).

Highlights:
- [ ] Finance capability (stocks, gold, forex, crypto)
- [ ] Search capability (web, news)
- [ ] Render capability (diagrams, charts)
- [ ] Weather capability
- [ ] Dream Engine — periodic memory consolidation
- [ ] Memory Router — L1/L2/L3 query routing
- [ ] MCP Adapter for external tool compatibility
- [ ] Web admin dashboard
- [ ] Multi-bot / multi-agent support

## Issues

- **GitHub Issues**: Create a repo and link here
- **Local tracking**: See `TODO.md` for design decisions and roadmap
