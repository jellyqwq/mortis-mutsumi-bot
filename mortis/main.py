"""Mortis CLI entry point.

Commands:
    mortis run      Start the bot (long-polling)
    mortis replay   Replay events from JSONL store
"""

from __future__ import annotations

import asyncio
import logging
import signal
import click
import structlog

from mortis.config import MortisConfig, build_system_prompt, load_config
from mortis.core.eventbus import EventBus
from mortis.core.runtime import TelegramRuntime
from mortis.storage.jsonl_store import JsonlStore
from mortis.storage.sqlite_store import SqliteStore
from mortis.capabilities.registry import CapabilityRegistry
from mortis.capabilities.telegram import TelegramCapability
from mortis.agent.runtime import AgentRuntime
from mortis.llm.client import LLMClient
from mortis.tools import ToolRegistry
from mortis.tools.sticker import STICKER_SCHEMA, make_sticker_executor
from mortis.tools.message_context import TOOL_SCHEMA, make_message_context_executor
from mortis.tools.web_search import TOOL_SCHEMA as WEB_SEARCH_SCHEMA, make_web_search_executor

logger = structlog.get_logger()


def setup_logging(debug: bool = False) -> None:
    """Configure structured logging."""
    level = logging.DEBUG if debug else logging.INFO

    # Standard logging — catch all module-level loggers
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)-5s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Third-party loggers: suppress HTTP request noise
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)

    # Structured logging — for structlog users
    structlog.configure(
        wrapper_class=structlog.make_filtering_bound_logger(level),
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
    )


def build_runtime(
    config: MortisConfig,
    restart_event: asyncio.Event | None = None,
) -> tuple[EventBus, TelegramRuntime, SqliteStore, AgentRuntime]:
    """Wire up all Mortis components.

    Returns the event bus, telegram runtime, sqlite store, and agent runtime
    so the caller can manage their lifecycle.
    """
    event_bus = EventBus()

    # --- Storage ---
    jsonl_store = JsonlStore(config.storage.jsonl_dir)
    sqlite_store = SqliteStore(config.storage.sqlite_path)

    async def store_event(event):
        await jsonl_store.append(event)
        await sqlite_store.insert_message(event)

    event_bus.subscribe(store_event, None)  # wildcard: all events

    # --- Capabilities ---
    registry = CapabilityRegistry()
    telegram_cap = TelegramCapability(
        token=config.bot.token,
        api_base=f"{config.bot.api_base}/bot{{token}}",
    )
    registry.register(telegram_cap)

    # --- LLM Client ---
    llm_client = None
    system_prompt = build_system_prompt(config.llm)
    if not system_prompt:
        logger.warning(
            "System prompt is empty! Check system_prompt_files in config. "
            "LLM will respond as base model without personality."
        )

    if not config.llm.api_key.startswith("$"):
        try:
            llm_client = LLMClient(config.llm)
            logger.info("LLM client created", model=config.llm.model)
        except Exception:
            logger.warning("LLM client not available — bot will run without AI replies")

    # --- Tool Registry ---
    tool_registry = ToolRegistry()
    tool_registry.register(
        "send_sticker",
        STICKER_SCHEMA,
        make_sticker_executor(telegram_cap, config.storage.sqlite_path),
    )
    tool_registry.register(
        "message_context",
        TOOL_SCHEMA,
        make_message_context_executor(config.storage.sqlite_path),
    )
    tool_registry.register(
        "web_search",
        WEB_SEARCH_SCHEMA,
        make_web_search_executor(),
    )

    # --- Agent Runtime ---
    agent = AgentRuntime(
        event_bus=event_bus,
        bot_username=config.bot.username,
        telegram_capability=telegram_cap,
        capability_registry=registry,
        restart_event=restart_event,
        llm_client=llm_client,
        system_prompt=system_prompt,
        stream_enabled=config.stream.enabled,
        stream_interval_ms=config.stream.update_interval_ms,
        trigger_on_mention=config.agent.trigger_on_mention,
        trigger_keywords=config.agent.trigger_keywords,
        random_reply_rate=config.agent.random_reply_rate,
        allowed_chats=config.agent.allowed_chats,
        admin_user_ids=config.agent.admin_user_ids,
        context_size=config.agent.context_size,
        context_dir=config.agent.context_dir,
        sqlite_path=config.storage.sqlite_path,
        tool_registry=tool_registry,
    )

    # --- Telegram Runtime ---
    tg_runtime = TelegramRuntime(
        token=config.bot.token,
        event_bus=event_bus,
        api_base=config.bot.api_base,
        polling_timeout=config.runtime.polling_timeout,
        polling_delay=config.runtime.polling_delay,
    )

    logger.info(
        "Mortis runtime built",
        bot_username=config.bot.username,
        trigger_on_mention=config.agent.trigger_on_mention,
        trigger_keywords=config.agent.trigger_keywords,
        random_reply_rate=config.agent.random_reply_rate,
        jsonl_dir=config.storage.jsonl_dir,
        sqlite_path=config.storage.sqlite_path,
    )

    return event_bus, tg_runtime, sqlite_store, agent


@click.group()
@click.option("--config", "-c", "config_path", default=None, help="Path to config file")
@click.option("--debug/--no-debug", default=False, help="Enable debug logging")
@click.pass_context
def cli(ctx: click.Context, config_path: str | None, debug: bool) -> None:
    """Mortis — Telegram-based Agent Runtime."""
    setup_logging(debug)
    ctx.ensure_object(dict)
    # Skip config loading for init — it creates the config files
    if ctx.invoked_subcommand != "init":
        ctx.obj["config"] = load_config(config_path)
    ctx.obj["config_path"] = config_path


@cli.command()
@click.pass_context
def run(ctx: click.Context) -> None:
    """Start the bot with long-polling."""
    config: MortisConfig = ctx.obj["config"]
    config_path: str | None = ctx.obj.get("config_path")

    if config.bot.token.startswith("$"):
        raise click.UsageError(
            "Bot token not configured. Set MORTIS_BOT_TOKEN environment variable "
            "or edit config/default.yaml."
        )

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    restart_event = asyncio.Event()
    event_bus, tg_runtime, sqlite_store, agent = build_runtime(config, restart_event)

    main_task: asyncio.Task | None = None
    _shutting_down = False

    async def _run() -> None:
        nonlocal event_bus, tg_runtime, sqlite_store, agent, config

        while True:
            await agent.sync_telegram_commands()
            poll_task = asyncio.create_task(tg_runtime.start(), name="poll")
            restart_task = asyncio.create_task(restart_event.wait(), name="restart-waiter")

            done, pending = await asyncio.wait(
                [poll_task, restart_task],
                return_when=asyncio.FIRST_COMPLETED,
            )

            # Cancel whichever didn't complete
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

            if restart_event.is_set():
                restart_event.clear()
                logger.info("Restarting — reloading config...")
                saved_offset = tg_runtime.offset
                await tg_runtime.stop()
                await sqlite_store.close()

                config = load_config(config_path)
                if config.bot.token.startswith("$"):
                    logger.error(
                        "Bot token not configured after reload. "
                        "Set MORTIS_BOT_TOKEN and restart manually."
                    )
                    return

                event_bus, tg_runtime, sqlite_store, agent = build_runtime(
                    config, restart_event,
                )
                tg_runtime.offset = saved_offset
                logger.info("Restart complete (offset=%d)", saved_offset)
            else:
                # Polling stopped normally
                break

    async def _shutdown() -> None:
        logger.info("Shutting down...")
        await tg_runtime.stop()
        await sqlite_store.close()

    def _handle_signal():
        nonlocal _shutting_down
        if _shutting_down:
            return
        _shutting_down = True
        logger.info("Received signal, stopping...")
        tg_runtime.stop()
        if main_task is not None:
            main_task.cancel()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _handle_signal)
        except NotImplementedError:
            pass

    try:
        main_task = loop.create_task(_run(), name="main")
        loop.run_until_complete(main_task)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        loop.run_until_complete(_shutdown())
        loop.close()

    logger.info("Mortis stopped")


@cli.command()
@click.option("--date", "-d", "date_str", default=None, help="Date to replay (YYYY-MM-DD)")
@click.option("--chat", "-c", "chat_id", type=int, default=None, help="Filter by chat_id")
@click.pass_context
@cli.command()
def init() -> None:
    """Create missing config files from templates."""
    from pathlib import Path

    created: list[str] = []

    # Workspace .md — create skeleton files, user fills in
    workspace = Path("config/workspace")
    workspace.mkdir(parents=True, exist_ok=True)
    for name in ("agent.md", "soul.md", "tools.md", "user.md"):
        target = workspace / name
        if not target.exists():
            target.write_text(f"# {name}\n# Configure your bot's personality here.\n")
            created.append(str(target))

    # Env configs
    for name in ("dev.yaml", "prod.yaml"):
        target = Path("config") / name
        if not target.exists():
            target.write_text(
                f"# {name} — created by 'mortis init'\n"
                "# Add overrides for config/default.yaml here.\n"
            )
            created.append(str(target))

    if created:
        print("Created:")
        for f in created:
            print(f"  {f}")
    else:
        print("All config files already exist.")


@cli.command()
@click.option("--src", "src_dir", required=True, help="Source data directory (e.g. data)")
@click.option("--dst", "dst_dir", required=True, help="Destination data directory (e.g. data/dev)")
def merge(src_dir: str, dst_dir: str) -> None:
    """Merge data from source dir into destination dir.

    Merges SQLite database (telegram_messages, deduped by message_id+chat_id)
    and JSONL event files (deduped by update_id). Stickers in dst are
    preserved; src stickers (if any) are skipped if dst has them.
    """
    import json
    import os
    import sqlite3
    import shutil
    from pathlib import Path

    src_db = os.path.join(src_dir, "mortis.db")
    dst_db = os.path.join(dst_dir, "mortis.db")
    src_updates = os.path.join(src_dir, "updates")
    dst_updates = os.path.join(dst_dir, "updates")

    # 1. Merge SQLite telegram_messages
    if os.path.exists(src_db) and os.path.exists(dst_db):
        src = sqlite3.connect(src_db)
        dst = sqlite3.connect(dst_db)
        src_cur = src.cursor()
        dst_cur = dst.cursor()
        src_count = src_cur.execute("SELECT COUNT(*) FROM telegram_messages").fetchone()[0]
        dst_count = dst_cur.execute("SELECT COUNT(*) FROM telegram_messages").fetchone()[0]
        existing_ids = {
            (r[0], r[1]) for r in
            dst_cur.execute("SELECT chat_id, message_id FROM telegram_messages").fetchall()
        }
        inserted = 0
        for row in src_cur.execute(
            "SELECT chat_id, user_id, message_id, topic_id, text, date, "
            "reply_to_message_id, update_id, event_type, raw_json "
            "FROM telegram_messages"
        ).fetchall():
            key = (row[0], row[2])  # (chat_id, message_id)
            if key in existing_ids:
                continue
            try:
                dst_cur.execute(
                    "INSERT INTO telegram_messages "
                    "(chat_id, user_id, message_id, topic_id, text, date, "
                    "reply_to_message_id, update_id, event_type, "
                    "sticker_file_id, sticker_emoji, raw_json) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?)",
                    row,
                )
                inserted += 1
            except Exception as exc:
                logger.warning("skip row: %s", exc)
        dst.commit()
        print(f"SQLite: src={src_count}, dst was {dst_count}, +{inserted} inserted")
        src.close()
        dst.close()
    else:
        print("SQLite: skipped (file not found on both sides)")

    # 2. Merge JSONL event files (recursive)
    if os.path.isdir(src_updates):
        for src_path in sorted(Path(src_updates).rglob("*.jsonl")):
            rel = src_path.relative_to(src_updates)
            dst_path = Path(dst_updates) / rel
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            src_lines = open(src_path).readlines()
            if dst_path.exists():
                existing = set()
                for line in open(dst_path):
                    try:
                        existing.add(json.loads(line).get("update_id"))
                    except Exception:
                        pass
                new = []
                for line in src_lines:
                    if not line.strip():
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    if d.get("update_id") not in existing:
                        new.append(line)
                if new:
                    with open(dst_path, "a") as f:
                        f.writelines(new)
                    print(f"{rel}: +{len(new)} events (was {len(existing)}, now {len(existing)+len(new)})")
                else:
                    print(f"{rel}: 0 new events")
            else:
                shutil.copy(src_path, dst_path)
                print(f"{rel}: copied {len(src_lines)} events (new file)")
    else:
        print(f"JSONL: src updates dir not found: {src_updates}")


@cli.command()
@click.option("--date", "-d", "date_str", default=None, help="Date to replay (YYYY-MM-DD)")
@click.option("--chat", "-c", "chat_id", type=int, default=None, help="Filter by chat_id")
@click.pass_context
def replay(ctx: click.Context, date_str: str | None, chat_id: int | None) -> None:
    """Replay events from the JSONL store."""
    config: MortisConfig = ctx.obj["config"]
    store = JsonlStore(config.storage.jsonl_dir)

    count = 0
    for event in store.read(date=date_str, chat_id=chat_id):
        ts = event.timestamp.isoformat() if event.timestamp else "?"
        print(f"[{ts}] {event.event_type.value} | chat={event.chat_id} | {event.text or ''}")
        count += 1

    logger.info("Replayed %d events", count)


@cli.command()
@click.option("--query", "-q", "query", required=True, help="FTS5 search query")
@click.option("--chat", "-c", "chat_id", type=int, default=None, help="Filter by chat_id")
@click.option("--limit", "-n", default=20, help="Max results")
@click.pass_context
def search(ctx: click.Context, query: str, chat_id: int | None, limit: int) -> None:
    """Search messages via FTS5."""
    import asyncio as _asyncio

    config: MortisConfig = ctx.obj["config"]
    store = SqliteStore(config.storage.sqlite_path)

    async def _search():
        return await store.search(query, chat_id=chat_id, limit=limit)

    results = _asyncio.run(_search())
    for row in results:
        print(f"[chat={row['chat_id']} msg={row['message_id']}] {row['text'] or ''}")
    logger.info("Found %d results", len(results))


if __name__ == "__main__":
    cli()
