# Mortis (mortis-mutsumi-bot)

Telegram-based Agent Runtime.  
Not a bot — an agent runtime that lives in Telegram.

## Quick Start

```bash
uv sync
uv run mortis init        # create config/dev.yaml + workspace/*.md

export MORTIS_BOT_TOKEN=123456:ABC-DEF1234
export DEEPSEEK_API_KEY=sk-your-key

# Edit personal config
vi config/dev.yaml
vi config/workspace/user.md

uv run mortis --config config/dev.yaml run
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

## CLI

| Command | Purpose |
|---|---|
| `mortis init` | Create missing config files from templates |
| `mortis run` | Start the bot with long-polling |
| `mortis replay` | Replay events from JSONL store |
| `mortis search` | Full-text search messages via SQLite FTS5 |
| `mortis merge` | Merge data (SQLite + JSONL) between dirs |

## Project Tree

```
mortis-mutsumi-bot/
├── mortis/
│   ├── config.py                  # Pydantic config + YAML deep merge + env var resolution
│   ├── main.py                    # CLI (click) + build_runtime wiring
│   ├── core/
│   │   ├── eventbus.py            # Async pub/sub event bus (fire-and-forget)
│   │   ├── events.py              # Event models + Telegram update parser
│   │   │                          # (sticker, edited, callback, reaction, member events)
│   │   ├── runtime.py             # Telegram long-polling with graceful shutdown
│   │   └── streaming.py           # Native sendMessageDraft streaming
│   │                              # (Bot API 9.5+) with debounce + editMessageText fallback
│   ├── agent/
│   │   └── runtime.py             # Session management, triggers (mention/keyword/random/reply),
│   │                              # commands, LLM dispatch, context persistence
│   ├── capabilities/
│   │   ├── base.py                # Capability abstract base class
│   │   ├── registry.py            # Capability registry (register, get, list_all)
│   │   └── telegram.py            # Telegram Bot API capability (sendMessage, sendSticker, etc.)
│   ├── llm/
│   │   ├── client.py              # AsyncOpenAI-based LLM client
│   │   │                          # - streaming chat(), non-streaming chat_complete()
│   │   │                          # - chat_with_tools() for OpenAI function calling
│   │   │                          # - get_balance(), list_models() (DeepSeek-specific)
│   │   ├── context.py             # L1 context → OpenAI messages (system/user/assistant)
│   │   └── tools.py               # Capability → OpenAI function schema converter
│   ├── tools/
│   │   ├── __init__.py            # ToolRegistry — pluggable tool system
│   │   └── sticker.py             # send_sticker tool — query DB + send via Telegram
│   └── storage/
│       ├── jsonl_store.py         # JSONL append-only event store (date-partitioned)
│       └── sqlite_store.py        # SQLite + FTS5 + stickers table
├── config/
│   ├── default.yaml               # ONLY config file in git — base config
│   ├── dev.yaml                   # Dev overrides (gitignored, created by init)
│   ├── prod.yaml                  # Prod overrides (gitignored, created by init)
│   ├── dev.yaml                   # Dev overrides (gitignored, created by init)
│   └── workspace/                 # Personality files (gitignored, created by init)
│       ├── agent.md               # Execution contract — read, decide, respond
│       ├── soul.md                # Personality pool (6 Mortis personas)
│       ├── user.md                # User profile
│       └── tools.md               # Available tools
├── tests/                         # 56 tests
│   ├── test_eventbus.py
│   ├── test_integration.py
│   ├── test_llm.py
│   └── test_runtime.py
├── pyproject.toml                 # UV project config
├── README.md                      # English
└── README_CN.md                   # 中文
```

## Data Flow

```
Telegram Update → Event (Pydantic) → EventBus ─┬→ JSONL (permanent)
                                                 ├→ SQLite + FTS5 (search)
                                                 ├→ Sticker library
                                                 └→ Agent Runtime
                                                       ↓
                                                  Trigger? (mention / keyword / reply / random)
                                                       ↓
                                                  Context (per-chat sliding window) + workspace/*.md
                                                       ↓
                                                  LLM + tools → stream reply + stickers
```

## Configuration

| File | Purpose |
|---|---|
| `config/default.yaml` | Base config (only config file in git) |
| `config/dev.yaml` | Dev overrides (gitignored) |
| `config/prod.yaml` | Prod overrides (gitignored) |
| `config/dev.yaml` | Dev overrides (gitignored) |
| `config/workspace/*.md` | Agent personality (gitignored) |

`${ENV_VAR}` patterns resolved at load time. `mortis init` creates
missing files from defaults. `git pull` never overwrites personal config.

## Personality

Edit `config/workspace/*.md` files to shape the agent:

| File | Purpose |
|---|---|
| `agent.md` | Execution contract — read context, decide, respond |
| `soul.md` | Personality pool (6 Mortis personas) |
| `user.md` | User profile — who the bot talks to |
| `tools.md` | Available tools and capabilities |

`/restart` reloads all workspace files. `/new` clears chat context only.

## LLM Features

- **Provider**: DeepSeek V4 Flash via OpenAI-compatible API
- **Streaming**: Native `sendMessageDraft` (Bot API 9.5+) — smooth animated drafts
- **Tool calling**: LLM can call `send_sticker` and other registered tools
- **Thinking mode**: Configurable `thinking_enabled` + `reasoning_effort` (high/max)
- **Context**: Rich records with role, names, reply chains, bot self-tracking
- **Balance**: `/model` shows DeepSeek account balance and available models
- **Per-chat persistence**: Context survives restarts (saved to JSONL per chat)

## Triggers

| Trigger | Description |
|---|---|
| Private chat | Always respond |
| Keyword | Message contains any trigger keyword |
| Reply | Replying to bot's own message |
| Mention | @bot_username in message |
| Random | Configurable probability for unprompted replies |

## Sticker System

- Incoming stickers auto-recorded in `stickers` table (file_id, emoji, set_name)
- `get_stickers_by_emoji("😊")` returns matches by use count
- LLM tool `send_sticker(emoji)` queries DB and sends via `sendSticker`
- Mood-based: LLM picks emoji matching conversation tone

## Pluggable Tools

`mortis/tools/` has a `ToolRegistry` — add new tools without touching runtime:

```python
# 1. mortis/tools/my_tool.py
MY_SCHEMA = {"type": "function", "function": {...}}
def make_executor(deps):
    async def execute(**kwargs): ...

# 2. main.py
tool_registry.register("my_tool", MY_SCHEMA, make_executor(...))
```

## Storage

- **JSONL** (`data/updates/YYYY/MM/DD.jsonl`): all Telegram updates, append-only
- **SQLite** (`data/mortis.db`): messages with FTS5, sticker library
- **Per-chat context** (`data/contexts/<session_key>.jsonl`): sliding window of recent messages with role, names, reply chains, bot self-tracking

## Deploy

```bash
# Fresh server
git clone <repo> && cd mortis-mutsumi-bot
uv sync
uv run mortis init
vi config/dev.yaml config/workspace/user.md
export MORTIS_BOT_TOKEN=xxx DEEPSEEK_API_KEY=sk-xxx
uv run mortis --config config/dev.yaml run

# Or with systemd
cat > /etc/systemd/system/mortis.service << EOF
[Unit]
Description=Mortis
After=network.target
[Service]
Type=simple
User=root
WorkingDirectory=/path/to/mortis-mutsumi-bot
Environment="MORTIS_BOT_TOKEN=xxx"
Environment="DEEPSEEK_API_KEY=sk-xxx"
ExecStart=/root/.local/bin/uv run mortis --config config/dev.yaml run
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
systemctl enable --now mortis
```

## Changelog

### 2026-06-24
- **Fix `mortis merge` SQLite dedup**: correct key order `(chat_id, message_id)` — previously reversed, causing all rows to be inserted as duplicates
- **Add `.claude/` to gitignore**
- **Auto-fetch old reply context**: when user replies to a message outside the context window, runtime auto-queries mortis.db for the referenced message and injects it into the LLM context — no tool call needed
- **message_context tool**: LLM can proactively fetch any message's context from SQLite via tool call
- **Reply context in messages**: `reply_to_message_id` + `reply_text` + `reply_chat_id` included in context records, formatted for LLM visibility
- **Dynamic chat_info**: LLM receives current session/chat type as system message (e.g. "Session: private:1828471572, Chat type: private")
- **Tool call loop**: properly interleaves assistant+tool messages per OpenAI API spec; tool results fed back to LLM for multi-tool conversations
- **Markdown rendering**: bot replies now use `parse_mode="Markdown"` so bold/italic/code in LLM output is properly rendered by Telegram clients

### 2026-06-23
- **Git hygiene**: only `config/default.yaml` in repo, rest gitignored + created by `mortis init`
- **Deep merge config**: env configs only override, not duplicate
- **Reply trigger**: bot responds to replies to its own messages
- **Native streaming**: `sendMessageDraft` (Bot API 9.5+) with editMessageText fallback
- **Sticker library**: auto-record incoming stickers, mood-based send via LLM tool calling
- **Pluggable tools**: `ToolRegistry` pattern in `mortis/tools/`
- **Rich context records**: role, first_name, username, sender_tag, reply chain
- **Bot self-tracking**: bot's responses saved to context as `role=assistant`
- **Commands never pollute context**: checked before appending to window
- **Commands**: `/tg_id`, `/new`, `/model`, `/restart`, `/status`, `/help`, `/capabilities`
- **Admin access control**: empty list = locked, public commands (`/tg_id`, `/new`)
- **Config auto-init**: `mortis init` creates missing config files
- **DeepSeek V4 Flash**: streaming + tool calling + thinking mode
- **Per-chat context persistence**: survives restarts via JSONL

## TODO / Roadmap

- [ ] Finance capability (stocks, gold, forex, crypto)
- [ ] Search capability (web, news)
- [ ] Render capability (diagrams, charts)
- [ ] Weather capability
- [ ] L2 / L3 memory router (SQLite history, dream consolidation)
- [ ] MCP Adapter for external tool compatibility
- [ ] Web admin dashboard
- [ ] Multi-bot / multi-agent support

## Issues

- **GitHub Issues**: Create a repo and link here
