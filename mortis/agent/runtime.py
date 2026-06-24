"""Agent Runtime — session management, commands, LLM, and trigger detection.

Manages per-session context windows, handles /commands, calls the LLM
for AI-generated replies, and determines when the agent should respond.
"""

from __future__ import annotations

import json
import logging
import random
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from mortis.core.eventbus import EventBus
from mortis.core.events import Event, EventType
from mortis.core.streaming import StreamManager
from mortis.llm.context import build_messages
from mortis import __version__

logger = logging.getLogger(__name__)

# Command handler: receives (event, telegram_capability) and returns nothing
CommandHandler = Callable[[Event, Any], Awaitable[None]]


def session_key(chat_id: int, topic_id: int | None = None) -> str:
    """Build a session key from chat and optional topic.

    Formats:
        private:<chat_id>
        group:<chat_id>
        group:<chat_id>:<topic_id>
    """
    if topic_id:
        return f"group:{chat_id}:{topic_id}"
    if chat_id < 0:
        return f"group:{chat_id}"
    return f"private:{chat_id}"


class AgentRuntime:
    """Agent runtime that manages sessions, commands, and trigger detection.

    Subscribes to the EventBus and maintains per-session context
    windows (L1: last N messages). Supports /commands (checked before
    triggers) and trigger detection (mention, keyword, random).
    """

    def __init__(
        self,
        event_bus: EventBus,
        bot_username: str = "mortis_bot",
        telegram_capability: Any = None,
        capability_registry: Any = None,
        restart_event: "asyncio.Event | None" = None,
        trigger_on_mention: bool = True,
        trigger_keywords: list[str] | None = None,
        random_reply_rate: float = 0.0,
        allowed_chats: list[int] | None = None,
        admin_user_ids: list[int] | None = None,
        llm_client: Any = None,
        system_prompt: str = "",
        stream_enabled: bool = True,
        stream_interval_ms: int = 1000,
        context_size: int = 20,
        context_dir: str | None = None,
        sqlite_path: str = "data/mortis.db",
        tool_registry: Any = None,
    ) -> None:
        self._event_bus = event_bus
        self._bot_username = bot_username.lower()
        self._telegram = telegram_capability
        self._registry = capability_registry
        self._restart_event = restart_event
        self._llm = llm_client
        self._system_prompt = system_prompt
        self._stream_enabled = stream_enabled
        self._stream_interval_ms = stream_interval_ms
        self._trigger_on_mention = trigger_on_mention
        self._trigger_keywords = [kw.lower() for kw in (trigger_keywords or [])]
        self._random_reply_rate = random_reply_rate
        self._allowed_chats: set[int] = set(allowed_chats or [])
        self._admin_user_ids: set[int] = set(admin_user_ids or [])
        self._context_size = context_size
        self._context_dir = context_dir
        self._sqlite_path = sqlite_path
        self._tool_registry = tool_registry
        self._start_time = time.monotonic()

        # Commands that don't require admin (always public)
        self._public_commands: set[str] = {"tg_id", "new"}

        # Command handlers: name -> (handler, description)
        self._commands: dict[str, tuple[CommandHandler, str]] = {}

        # Per-session message buffers
        self._contexts: dict[str, list[dict[str, Any]]] = defaultdict(list)

        # Register built-in commands
        self._register_builtin_commands()

        # Subscribe to message events
        self._event_bus.subscribe(self._on_message, EventType.MESSAGE_RECEIVED)
        self._event_bus.subscribe(self._on_message, EventType.MESSAGE_EDITED)

    @property
    def _sqlite(self):
        """Lazily initialized SQLite store instance."""
        if not hasattr(self, "_sqlite_instance"):
            from mortis.storage.sqlite_store import SqliteStore
            self._sqlite_instance = SqliteStore(self._sqlite_path)
        return self._sqlite_instance

    async def _fetch_reply_context(
        self,
        event: Event,
        context: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Check if the triggering message's reply target is in context.

        If not, fetch the replied-to message from SQLite and prepend it
        to the context so the LLM always has the referenced message content.
        """
        raw_msg = event.raw_update.get("message", {})
        reply_to_id = raw_msg.get("reply_to_message", {}).get("message_id")
        if not reply_to_id:
            return context

        # Already in context?
        if any(msg.get("message_id") == reply_to_id for msg in context):
            return context

        logger.info(
            "reply_to_message_id=%s not in context — fetching from SQLite",
            reply_to_id,
        )

        # Fetch from SQLite
        target, msgs_before, msgs_after = await self._sqlite.get_message_with_context(
            event.chat_id, reply_to_id, n_before=0, n_after=0
        )

        if target is None:
            logger.warning(
                "reply_to_message_id=%s not found in SQLite for chat_id=%s",
                reply_to_id, event.chat_id,
            )
            return context

        # Build context records for the fetched messages
        fetched: list[dict[str, Any]] = []
        for m in msgs_before:
            fetched.append({
                "role": "user",
                "user_id": m.get("user_id"),
                "message_id": m.get("message_id"),
                "first_name": "",
                "username": "",
                "sender_tag": "",
                "text": m.get("text") or "",
                "date": m.get("date"),
                "reply_to_message_id": m.get("reply_to_message_id"),
                "reply_text": "",
            })
        # The target message (what was replied to)
        fetched.append({
            "role": "user",
            "user_id": target.get("user_id"),
            "message_id": target.get("message_id"),
            "first_name": "",
            "username": "",
            "sender_tag": "",
            "text": target.get("text") or "",
            "date": target.get("date"),
            "reply_to_message_id": target.get("reply_to_message_id"),
            "reply_text": "",
        })
        for m in msgs_after:
            fetched.append({
                "role": "user",
                "user_id": m.get("user_id"),
                "message_id": m.get("message_id"),
                "first_name": "",
                "username": "",
                "sender_tag": "",
                "text": m.get("text") or "",
                "date": m.get("date"),
                "reply_to_message_id": m.get("reply_to_message_id"),
                "reply_text": "",
            })

        logger.info("Fetched %d reply context messages", len(fetched))
        return fetched + context

    def register_command(
        self, name: str, handler: CommandHandler, description: str = ""
    ) -> None:
        """Register a /command handler.

        `name` should be the command without slash (e.g. "chat_id" for /chat_id).
        `description` is shown in the Telegram command menu.
        """
        self._commands[name] = (handler, description)
        logger.info("Registered command: /%s — %s", name, description)

    async def sync_telegram_commands(self) -> None:
        """Push registered commands to Telegram via setMyCommands."""
        if self._telegram is None:
            return
        commands = [
            {"command": name, "description": desc}
            for name, (_, desc) in self._commands.items()
        ]
        await self._telegram.call("setMyCommands", commands=commands)
        logger.info("Synced %d commands to Telegram", len(commands))

    def _register_builtin_commands(self) -> None:
        self.register_command("tg_id", _cmd_tg_id, "Show chat ID and user ID")
        self.register_command("status", self._make_cmd_status(), "Bot status and uptime")
        self.register_command("help", self._make_cmd_help(), "List all commands")
        self.register_command("capabilities", self._make_cmd_capabilities(), "List capabilities")
        self.register_command("model", self._make_cmd_model(), "Show current AI model")
        self.register_command("restart", self._make_cmd_restart(), "Reload config and restart bot")
        self.register_command("new", self._make_cmd_new(), "Clear current chat context")

    def _context_path(self, session_id: str) -> str:
        return f"{self._context_dir}/{session_id}.jsonl"

    def _load_context(self, session_id: str) -> list[dict[str, Any]]:
        """Load persisted context from disk."""
        import json
        import os
        path = self._context_path(session_id)
        if not os.path.exists(path):
            return []
        messages: list[dict[str, Any]] = []
        try:
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        messages.append(json.loads(line))
        except Exception:
            logger.exception("Failed to load context for %s", session_id)
            return []
        return messages[-self._context_size:]

    def _save_context(self, session_id: str, messages: list[dict[str, Any]]) -> None:
        """Persist context to disk. No-op if context_dir is None."""
        if self._context_dir is None:
            return
        import json
        import os
        os.makedirs(self._context_dir, exist_ok=True)
        try:
            with open(self._context_path(session_id), "w") as f:
                for msg in messages:
                    f.write(json.dumps(msg, ensure_ascii=False) + "\n")
        except Exception:
            logger.exception("Failed to save context for %s", session_id)

    def _build_context_msg(self, event: Event, role: str = "user") -> dict[str, Any]:
        """Build a rich context record from an event."""
        raw_msg = event.raw_update.get("message", {})
        raw_from = raw_msg.get("from", {})
        reply_to = raw_msg.get("reply_to_message", {})
        return {
            "role": role,
            "user_id": event.user_id,
            "message_id": event.message_id,
            "first_name": raw_from.get("first_name", ""),
            "username": raw_from.get("username", ""),
            "sender_tag": raw_msg.get("sender_tag", ""),
            "text": event.text or "",
            "date": event.date,
            "reply_to_message_id": reply_to.get("message_id"),
            "reply_text": reply_to.get("text") or "",
            "reply_chat_id": reply_to.get("chat", {}).get("id"),
        }

    def _format_chat_info(self, event: Event, session_id: str) -> str:
        """Build dynamic session info string for the LLM."""
        parts = [f"Session: {session_id}"]
        if event.chat_id is not None:
            chat_data = event.data.get("chat", {})
            chat_type = chat_data.get("type", "unknown")
            if chat_type == "private":
                parts.append(f"Chat type: private (direct message)")
            elif chat_type == "supergroup":
                title = chat_data.get("title", "unknown group")
                parts.append(f"Chat type: supergroup, group: {title}")
            elif chat_type == "group":
                title = chat_data.get("title", "unknown group")
                parts.append(f"Chat type: group, group: {title}")
        return "\n".join(parts)

    async def _on_message(self, event: Event) -> None:
        """Handle an incoming message event."""
        if event.chat_id is None:
            return

        # Build message record for context
        msg = self._build_context_msg(event, role="user")

        # Determine session
        topic_id = None
        chat_data = event.data.get("chat", {})
        if chat_data.get("is_forum") or chat_data.get("is_topic_message"):
            topic_id = event.data.get("message_thread_id")

        sid = session_key(event.chat_id, topic_id)

        logger.info(
            "MSG IN — session=%s user=%s msg_id=%s text=%.200s",
            sid, event.user_id, event.message_id, event.text or "",
        )

        # Commands — checked first, don't add to context
        if await self._try_command(event, sid):
            return

        # Lazy-load persisted context on first access
        if sid not in self._contexts:
            self._contexts[sid] = self._load_context(sid)

        # Append to context, trim to window size
        ctx = self._contexts[sid]
        ctx.append(msg)
        if len(ctx) > self._context_size:
            self._contexts[sid] = ctx[-self._context_size:]
        self._save_context(sid, self._contexts[sid])

        # Check if we should respond
        trigger_reason = self._should_respond(event)
        if trigger_reason:
            logger.info(
                "Triggered in session %s (reason=%s): %s",
                sid, trigger_reason, event.text,
            )
            await self._handle_trigger(event, sid)
        else:
            logger.info(
                "MSG IGNORED — session=%s chat=%s user=%s "
                "mention=%s keywords=%s random=%.3f whitelist=%s text=%.100s",
                sid, event.chat_id, event.user_id,
                self._trigger_on_mention, self._trigger_keywords,
                self._random_reply_rate,
                sorted(self._allowed_chats) if self._allowed_chats else "all",
                event.text or "",
            )

    async def _try_command(self, event: Event, session_id: str) -> bool:
        """Check if the message is a /command and route it.

        Returns True if a command was handled, False otherwise.
        """
        text = (event.text or "").strip()
        if not text.startswith("/"):
            return False

        # Parse command name (handle /cmd@bot_username format)
        cmd_part = text.split()[0][1:]  # remove leading /
        if "@" in cmd_part:
            cmd_name, _, cmd_bot = cmd_part.partition("@")
            if cmd_bot.lower() != self._bot_username:
                return False  # command for a different bot
        else:
            cmd_name = cmd_part

        entry = self._commands.get(cmd_name)
        if entry is None:
            return False
        handler, _ = entry

        # Admin check: /tg_id is public, other commands require admin
        if cmd_name not in self._public_commands:
            if event.user_id not in self._admin_user_ids:
                logger.info(
                    "Command /%s denied for non-admin user %s",
                    cmd_name, event.user_id,
                )
                if self._telegram is not None:
                    try:
                        await self._telegram.call(
                            "sendMessage",
                            chat_id=event.chat_id,
                            text=f"/{cmd_name} requires admin privileges.",
                        )
                    except Exception:
                        pass
                return True

        logger.info(
            "Command /%s in session %s from user %s",
            cmd_name, session_id, event.user_id,
        )
        try:
            await handler(event, self._telegram)
        except Exception as exc:
            logger.exception("Command /%s failed", cmd_name)
            if self._telegram is not None:
                try:
                    await self._telegram.call(
                        "sendMessage",
                        chat_id=event.chat_id,
                        text=f"/{cmd_name} failed: {exc}",
                    )
                except Exception:
                    logger.exception("Failed to send error reply for /%s", cmd_name)
        return True

    def _should_respond(self, event: Event) -> str | None:
        """Determine if the agent should respond to this event.

        Returns the trigger reason string if should respond, None otherwise.
        """
        if event.chat_id is None:
            return None

        # Whitelist check — if non-empty, only allowed chats get responses
        if self._allowed_chats and event.chat_id not in self._allowed_chats:
            return None

        # Always respond in private chat
        if event.chat_id > 0:
            return "private"

        text = (event.text or "").lower()

        # Check keyword matches (any keyword wins)
        for kw in self._trigger_keywords:
            if kw.lower() in text:
                return f"keyword:{kw}"

        # Check reply to bot's own message
        raw_msg = event.raw_update.get("message", {})
        reply_to = raw_msg.get("reply_to_message", {})
        if reply_to.get("from", {}).get("username", "").lower() == self._bot_username:
            return "reply"

        # Check @mention
        if self._trigger_on_mention:
            mention = f"@{self._bot_username}"
            if mention in text:
                return "mention"
            # Also check Telegram entities for structured mentions
            for entity in raw_msg.get("entities", []):
                if entity.get("type") == "mention":
                    offset = entity.get("offset", 0)
                    length = entity.get("length", 0)
                    mention_text = (raw_msg.get("text") or "")[offset:offset + length]
                    if mention_text.lower() == mention:
                        return "mention"

        # Random reply — occasionally chime in unprompted
        if self._random_reply_rate > 0 and random.random() < self._random_reply_rate:
            return "random"

        return None

    def _make_cmd_status(self) -> CommandHandler:
        agent = self

        async def handler(event: Event, telegram: Any) -> None:
            if telegram is None:
                return
            uptime_s = int(time.monotonic() - agent._start_time)
            h, m = divmod(uptime_s // 60, 60)
            lines = [
                f"Mortis {__version__}",
                f"Uptime: {h}h {m}m",
                f"Triggers: mention={'on' if agent._trigger_on_mention else 'off'}",
                f"Keywords: {agent._trigger_keywords or '[]'}",
                f"Random rate: {agent._random_reply_rate}",
                f"Allowed chats: {sorted(agent._allowed_chats) if agent._allowed_chats else 'all'}",
                f"Sessions: {len(agent._contexts)}",
            ]
            await telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text="\n".join(lines),
            )

        return handler

    def _make_cmd_help(self) -> CommandHandler:
        agent = self

        async def handler(event: Event, telegram: Any) -> None:
            if telegram is None:
                return
            lines = ["Available commands:", ""]
            for name in sorted(agent._commands.keys()):
                _, desc = agent._commands[name]
                if desc:
                    lines.append(f"/{name} - {desc}")
                else:
                    lines.append(f"/{name}")
            await telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text="\n".join(lines),
            )

        return handler

    def _make_cmd_capabilities(self) -> CommandHandler:
        agent = self

        async def handler(event: Event, telegram: Any) -> None:
            if telegram is None:
                return
            if agent._registry is None:
                caps = ["(no registry configured)"]
            else:
                caps = agent._registry.list_all() or ["(none registered)"]
            lines = ["Capabilities:", ""] + [f"  - {c}" for c in caps]
            await telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text="\n".join(lines),
            )

        return handler

    def _make_cmd_model(self) -> CommandHandler:
        agent = self

        async def handler(event: Event, telegram: Any) -> None:
            if telegram is None:
                return
            if agent._llm is not None:
                info = agent._llm.config_info
                lines = [
                    f"Model: {agent._llm.model}",
                    f"Temperature: {info['temperature']}",
                    f"Max tokens: {info['max_tokens']}",
                ]
                if info.get("thinking_enabled"):
                    lines.append(f"Thinking: on (effort={info['reasoning_effort']})")
                balance = await agent._llm.get_balance()
                if balance:
                    lines.append(f"Balance: {balance}")
                models = await agent._llm.list_models()
                if models:
                    lines.append("\nAvailable models:")
                    for m in models:
                        marker = "  ← current" if m == agent._llm.model else ""
                        lines.append(f"  {m}{marker}")
                text = "\n".join(lines)
            else:
                text = "No LLM model configured. Set DEEPSEEK_API_KEY and restart."
            await telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text=text,
            )

        return handler

    def _make_cmd_new(self) -> CommandHandler:
        agent = self

        async def handler(event: Event, telegram: Any) -> None:
            if telegram is None:
                return
            sid = session_key(event.chat_id, event.data.get("message_thread_id"))
            agent._contexts[sid] = []
            import os
            try:
                os.remove(agent._context_path(sid))
            except FileNotFoundError:
                pass
            await telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text="Context cleared. Fresh start! 🧠",
            )

        return handler

    def _make_cmd_restart(self) -> CommandHandler:
        agent = self

        async def handler(event: Event, telegram: Any) -> None:
            if telegram is None:
                return
            if agent._restart_event is None:
                await telegram.call(
                    "sendMessage",
                    chat_id=event.chat_id,
                    text="Restart is not available (no restart event configured).",
                )
                return
            await telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text="Restarting...",
            )
            agent._restart_event.set()

        return handler

    async def _handle_trigger(self, event: Event, session_id: str) -> None:
        """Called when the agent should respond.

        Builds prompt, calls LLM with tools, and streams the reply back.
        Bot's reply is appended to context as role=assistant.
        """
        if self._telegram is None:
            return

        context = self._contexts[session_id]

        # Auto-fetch reply context from SQLite if not in current context
        context = await self._fetch_reply_context(event, context)

        logger.info(
            "Agent triggered — session=%s, context_size=%d",
            session_id, len(context),
        )

        if self._llm is None:
            text = "No LLM configured. Set DEEPSEEK_API_KEY and restart."
            await self._telegram.call(
                "sendMessage",
                chat_id=event.chat_id,
                text=text,
            )
            logger.info(
                "MSG OUT — session=%s chat=%s text=%s",
                session_id, event.chat_id, text,
            )
            return

        messages = build_messages(
            system_prompt=self._system_prompt,
            context=context,
            current_text=event.text or "",
            chat_info=self._format_chat_info(event, session_id),
        )

        # Build tools from capabilities
        tools = self._build_tools()

        logger.info(
            "LLM request — session=%s system_prompt_len=%d context_msgs=%d total_msgs=%d tools=%d",
            session_id, len(self._system_prompt), len(context), len(messages), len(tools),
        )

        response_text = ""
        if tools:
            conversation: list[dict[str, Any]] = list(messages)
            max_loops = 5
            for _ in range(max_loops):
                response = await self._llm.chat_with_tools(conversation, tools)
                response_text = response.text

                if not response.tool_calls:
                    break

                # Append assistant message with tool_calls first (API requires this ordering)
                conversation.append({
                    "role": "assistant",
                    "content": response_text or None,
                    "tool_calls": [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc["arguments"]) if isinstance(tc["arguments"], dict) else tc["arguments"],
                            },
                        }
                        for tc in response.tool_calls
                    ],
                })

                # Execute tools and append tool results
                for tc in response.tool_calls:
                    logger.info("TOOL CALL — name=%s args=%s", tc["name"], tc.get("arguments"))
                    result = await self._execute_tool(tc, event)
                    conversation.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": result or "(tool returned no output)",
                    })

            # Send text response
            if response_text.strip():
                await self._telegram.call(
                    "sendMessage",
                    chat_id=event.chat_id,
                    text=response_text,
                    parse_mode="Markdown",
                )
            logger.info(
                "MSG OUT — session=%s chat=%s len=%d text=%.200s",
                session_id, event.chat_id, len(response_text), response_text,
            )
        elif self._stream_enabled:
            response_text = await self._stream_reply(event, messages, session_id)
        else:
            response_text = await self._complete_reply(event, messages, session_id)

        # Save bot's response to context for future reference
        if response_text:
            bot_msg = {
                "role": "assistant",
                "user_id": None,
                "message_id": None,
                "first_name": self._bot_username,
                "username": self._bot_username,
                "sender_tag": "",
                "text": response_text,
                "date": None,
                "reply_to_message_id": event.message_id,
                "reply_text": "",
            }
            ctx = self._contexts[session_id]
            ctx.append(bot_msg)
            if len(ctx) > self._context_size:
                self._contexts[session_id] = ctx[-self._context_size:]
            self._save_context(session_id, self._contexts[session_id])

    def _build_tools(self) -> list[dict[str, Any]]:
        """Build OpenAI tool definitions from tool registry + capabilities."""
        from mortis.llm.tools import capability_to_tool_schema
        tools = []
        if self._tool_registry is not None:
            tools.extend(self._tool_registry.get_schemas())
        if self._registry is not None:
            for name in self._registry.list_all():
                cap = self._registry.get(name)
                if cap:
                    tools.append(capability_to_tool_schema(cap))
        return tools

    async def _execute_tool(self, tool_call: dict, event: Event) -> str | None:
        """Execute a tool call from the LLM. Returns the tool's output string."""
        name = tool_call["name"]
        args = tool_call.get("arguments", {})

        # Try tool registry first
        if self._tool_registry is not None:
            try:
                exec_args = {**args}
                if "chat_id" not in exec_args:
                    exec_args["chat_id"] = event.chat_id
                result = await self._tool_registry.execute(name, **exec_args)
                if result is not None:
                    return result
            except KeyError:
                pass  # not in tool registry, try capability registry

        # Fall back to capability registry
        if self._registry is not None:
            cap = self._registry.get(name)
            if cap:
                try:
                    await cap.execute(**args)
                except Exception:
                    logger.exception("Tool %s failed", name)

        return None

    async def _stream_reply(
        self, event: Event, messages: list[dict[str, Any]], session_id: str
    ) -> str:
        """Stream LLM response token-by-token. Returns the final text."""
        stream = StreamManager(
            self._telegram,
            event.chat_id,
            interval_ms=self._stream_interval_ms,
        )
        await stream.start()
        full_response: list[str] = []
        try:
            async for token in self._llm.chat(messages):
                full_response.append(token)
                await stream.feed(token)
        except Exception:
            logger.exception("LLM streaming failed — session=%s", session_id)
        response_text = "".join(full_response)
        logger.info(
            "MSG OUT — session=%s chat=%s len=%d text=%.200s",
            session_id, event.chat_id, len(response_text), response_text,
        )
        await stream.finish()
        return response_text

    async def _complete_reply(
        self, event: Event, messages: list[dict[str, Any]], session_id: str
    ) -> str:
        """Get full LLM response and send in one message. Returns the text."""
        try:
            text = await self._llm.chat_complete(messages)
        except Exception:
            logger.exception("LLM completion failed — session=%s", session_id)
            text = "Sorry, I couldn't generate a response."

        logger.info(
            "MSG OUT — session=%s chat=%s len=%d text=%.200s",
            session_id, event.chat_id, len(text or ""), text or "",
        )

        await self._telegram.call(
            "sendMessage",
            chat_id=event.chat_id,
            text=text or "(no response)",
        )
        return text or ""

    def get_context(self, session_id: str) -> list[dict[str, Any]]:
        """Get the current context window for a session."""
        return list(self._contexts.get(session_id, []))


# --- Built-in command handlers ---


async def _cmd_tg_id(event: Event, telegram: Any) -> None:
    """Send the current chat ID and user ID back to the chat."""
    if telegram is None:
        logger.warning("Cannot execute /tg_id: no telegram capability")
        return

    chat_type = "private" if (event.chat_id or 0) > 0 else "group/supergroup"
    await telegram.call(
        "sendMessage",
        chat_id=event.chat_id,
        text=(
            f"Chat ID: `{event.chat_id}`\n"
            f"User ID: `{event.user_id}`\n"
            f"Type: {chat_type}"
        ),
        parse_mode="MarkdownV2",
    )
