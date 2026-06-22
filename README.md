# Mortis (mortis-mutsumi-bot)

Telegram-based Agent Runtime.  
Not a bot — an agent runtime that lives in Telegram.

## Quick Start

```bash
uv sync

export MORTIS_BOT_TOKEN=123456:ABC-DEF1234
export DEEPSEEK_API_KEY=sk-your-key

uv run mortis run
```

## Dev / Prod

```bash
uv run mortis --config config/dev.yaml run
uv run mortis --config config/prod.yaml run
```

Configs use deep merge: `default.yaml` as base, env configs only override
fields they specify. No need to duplicate unchanged settings.

## Commands

| Command | Access | Description |
|---|---|---|
| `/tg_id` | Public | Show chat ID and user ID |
| `/new` | Public | Clear current chat context |
| `/status` | Admin | Bot version, uptime, triggers, sessions |
| `/help` | Admin | List all commands |
| `/model` | Admin | LLM model, config, balance, available models |
| `/capabilities` | Admin | List registered capabilities |
| `/restart` | Admin | Reload config and restart (preserves --config path) |

## Project Structure

```
mortis-mutsumi-bot/
├── mortis/
│   ├── config.py                  # Pydantic config + YAML deep merge
│   ├── main.py                    # CLI (click) + build_runtime wiring
│   ├── core/
│   │   ├── eventbus.py            # Async pub/sub event bus
│   │   ├── events.py              # Event models + Telegram update parser
│   │   ├── runtime.py             # Telegram long-polling
│   │   └── streaming.py           # sendMessageDraft native streaming
│   ├── agent/
│   │   └── runtime.py             # Sessions, triggers, commands, LLM dispatch
│   ├── capabilities/
│   │   ├── base.py                # Capability ABC
│   │   ├── registry.py            # Capability registry
│   │   └── telegram.py            # Telegram Bot API capability
│   ├── llm/
│   │   ├── client.py              # Async LLM client + tool calling
│   │   ├── context.py             # L1 context → OpenAI messages
│   │   └── tools.py               # Capability → OpenAI function schema
│   ├── tools/
│   │   ├── __init__.py            # ToolRegistry — pluggable tool system
│   │   └── sticker.py             # send_sticker tool
│   └── storage/
│       ├── jsonl_store.py         # JSONL append-only fact store
│       └── sqlite_store.py        # SQLite + FTS5 + sticker library
├── config/
│   ├── default.yaml               # Base config (committed)
│   ├── dev.yaml                   # Dev overrides (committed)
│   ├── prod.yaml                  # Prod overrides (committed)
│   ├── local.yaml                 # Personal overrides (gitignored)
│   └── workspace/
│       ├── agent.md               # Execution contract
│       ├── soul.md                # Personality pool (6 Mortis personas)
│       ├── user.md                # User profile
│       └── tools.md               # Available capabilities
├── tests/
│   ├── test_eventbus.py
│   ├── test_integration.py
│   ├── test_llm.py
│   └── test_runtime.py
├── TODO.md                        # Architecture design doc
├── README.md                      # English
└── README_CN.md                   # Chinese
```

## Data Flow

```
Telegram Update → Event (Pydantic) → EventBus ─┬→ JSONL (permanent)
                                                 ├→ SQLite + FTS5 (search)
                                                 ├→ Sticker library
                                                 └→ Agent Runtime
                                                       ↓
                                                  Trigger? (mention / keyword / random)
                                                       ↓
                                                  Context + workspace/*.md
                                                       ↓
                                                  LLM + tools → stream reply + stickers
```

## Configuration

| File | Purpose |
|---|---|
| `config/default.yaml` | Base config (committed, no secrets) |
| `config/dev.yaml` | Dev overrides |
| `config/prod.yaml` | Prod overrides |
| `config/local.yaml` | Personal overrides (gitignored) |
| `config/workspace/*.md` | Agent personality (committed) |

Configs use deep merge: `default.yaml` loaded first, then `--config` file
overrides only the fields it specifies. `${ENV_VAR}` resolved at load time.

## Personality

Edit `config/workspace/` files to shape the agent:

| File | Purpose |
|---|---|
| `agent.md` | Execution contract — read context, decide, respond |
| `soul.md` | 6 Mortis personas with tone rules, random selection |
| `user.md` | User profile — who the bot talks to |
| `tools.md` | Available tools and capabilities |

`/restart` reloads all workspace files. `/new` clears chat context only.

## LLM Features

- **Streaming**: Native `sendMessageDraft` (Bot API 9.5+) — smooth animated drafts
- **Tool calling**: LLM can call `send_sticker` and other registered tools
- **Thinking mode**: Configurable `thinking_enabled` + `reasoning_effort` (high/max)
- **Context**: Rich records with role, names, reply chains; bot self-tracking
- **Balance**: `/model` shows DeepSeek account balance and available models

## Sticker System

- Incoming stickers recorded in `stickers` table (file_id, emoji, set_name, type)
- `get_stickers_by_emoji("😊")` → returns matching stickers by use count
- LLM tool `send_sticker(emoji)` → queries DB → sends via `sendSticker`
- Mood-based: LLM picks emoji matching conversation tone

## Tools

Pluggable tool system in `mortis/tools/`. Add a tool:

```python
# 1. mortis/tools/my_tool.py
MY_SCHEMA = {"type": "function", "function": {...}}
def make_executor(deps):
    async def execute(**kwargs): ...

# 2. main.py
tool_registry.register("my_tool", MY_SCHEMA, make_executor(...))
```

LLM automatically sees all registered tools and can call them.

## Run Tests

```bash
uv run pytest
```

## Changelog

### 2026-06-22
- **LLM**: DeepSeek V4 Flash with streaming, tool calling, thinking mode
- **Streaming**: Native `sendMessageDraft` — smooth animated drafts
- **Tools**: Pluggable tool system with `send_sticker` mood-based stickers
- **Stickers**: Library with emoji-indexed search, auto-recorded from chats
- **Config**: Deep merge — env configs only override, not replace
- **Context**: Rich records (role, names, reply chains), bot self-tracking
- **Commands**: `/tg_id`, `/new`, `/model`, `/restart`, `/status`, `/help`, `/capabilities`
- **Admin**: User-level access control, public commands (`/tg_id`, `/new`)
- **Storage**: JSONL events + SQLite FTS5 + sticker library

## TODO

See [TODO.md](TODO.md) for the full architecture roadmap.

- [ ] Finance capability (stocks, gold, forex, crypto)
- [ ] Search capability (web, news)
- [ ] Render capability (diagrams, charts)
- [ ] Weather capability
- [ ] Dream Engine — periodic memory consolidation
- [ ] Memory Router — L1/L2/L3 query routing
- [ ] MCP Adapter — external tool compatibility
- [ ] Web admin dashboard
- [ ] Multi-bot / multi-agent support

## Issues

- **GitHub Issues**: Create a repo and link here
- **Local tracking**: See `TODO.md` for design decisions and roadmap
