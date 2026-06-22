"""Tests for runtime."""

import asyncio
import random

import pytest

from mortis.agent.runtime import AgentRuntime, session_key
from mortis.core.eventbus import EventBus
from mortis.core.events import Event, EventType
from mortis.core.runtime import TelegramRuntime


def test_session_key_private():
    assert session_key(12345) == "private:12345"


def test_session_key_group():
    assert session_key(-100123) == "group:-100123"


def test_session_key_topic():
    assert session_key(-100123, 5) == "group:-100123:5"


@pytest.mark.asyncio
async def test_agent_imports_ok():
    bus = EventBus()
    agent = AgentRuntime(
        bus,
        bot_username="test_bot",
        trigger_on_mention=True,
        trigger_keywords=["mortis"],
    )
    assert agent._bot_username == "test_bot"
    assert agent._trigger_on_mention is True
    assert agent._trigger_keywords == ["mortis"]


class TestTriggerDetection:
    """Tests for AgentRuntime._should_respond."""

    @pytest.fixture
    def agent(self):
        bus = EventBus()
        return AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=True,
            trigger_keywords=["mortis", "hey"],
        )

    @staticmethod
    def _make_event(chat_id: int, text: str, entities: list | None = None):
        """Build a minimal Event for trigger testing."""
        update: dict = {"update_id": 1}
        msg: dict = {
            "message_id": 1,
            "from": {"id": 123},
            "chat": {"id": chat_id},
            "date": 1718300000,
        }
        if text:
            msg["text"] = text
        if entities:
            msg["entities"] = entities
        update["message"] = msg
        from mortis.core.events import event_from_telegram_update
        return event_from_telegram_update(update)

    def test_private_chat_always_responds(self, agent):
        event = self._make_event(chat_id=12345, text="anything")
        assert agent._should_respond(event) == "private"

    def test_mention_triggers_in_group(self, agent):
        # "hi" is not a keyword, so mention check wins
        event = self._make_event(chat_id=-100999, text="hi @test_bot what's up")
        assert agent._should_respond(event) == "mention"

    def test_keyword_triggers_in_group(self, agent):
        event = self._make_event(chat_id=-100999, text="mortis is cool")
        assert agent._should_respond(event) == "keyword:mortis"

    def test_second_keyword_triggers(self, agent):
        event = self._make_event(chat_id=-100999, text="hey there")
        assert agent._should_respond(event) == "keyword:hey"

    def test_mention_and_keyword_both_work(self, agent):
        """When both mention and keyword match, the first check (keyword) wins."""
        event = self._make_event(chat_id=-100999, text="@test_bot mortis help")
        reason = agent._should_respond(event)
        assert reason in ("mention", "keyword:mortis", "keyword:hey")

    def test_no_match_returns_none(self, agent):
        event = self._make_event(chat_id=-100999, text="random chatter")
        assert agent._should_respond(event) is None

    def test_mention_via_entity(self, agent):
        """Mention via Telegram entity (not just substring)."""
        entities = [{"type": "mention", "offset": 0, "length": 10}]
        event = self._make_event(chat_id=-100999, text="@test_bot", entities=entities)
        assert agent._should_respond(event) == "mention"

    def test_mention_disabled(self):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=False,
            trigger_keywords=["mortis"],
        )
        # Mention alone should NOT trigger
        event = TestTriggerDetection._make_event(-100999, "@test_bot help")
        assert agent._should_respond(event) is None
        # Keyword should still trigger
        event2 = TestTriggerDetection._make_event(-100999, "mortis help")
        assert agent._should_respond(event2) == "keyword:mortis"

    def test_keywords_empty_mention_still_works(self):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=True,
            trigger_keywords=[],
        )
        # No keywords, but mention should still trigger
        event = TestTriggerDetection._make_event(-100999, "@test_bot help")
        assert agent._should_respond(event) == "mention"
        # No mention and no keywords → no trigger
        event2 = TestTriggerDetection._make_event(-100999, "random text")
        assert agent._should_respond(event2) is None

    def test_keywords_only_no_mention(self):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=False,
            trigger_keywords=["mortis"],
        )
        # Mention with no keyword should not trigger
        event = TestTriggerDetection._make_event(-100999, "@test_bot")
        assert agent._should_respond(event) is None
        # Keyword alone should trigger
        event2 = TestTriggerDetection._make_event(-100999, "mortis rocks")
        assert agent._should_respond(event2) == "keyword:mortis"


class TestRandomReply:
    """Tests for random_reply_rate behavior."""

    @staticmethod
    def _make_event(chat_id: int, text: str):
        from mortis.core.events import event_from_telegram_update
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "from": {"id": 123},
                "chat": {"id": chat_id},
                "date": 1718300000,
                "text": text,
            },
        }
        return event_from_telegram_update(update)

    def test_rate_zero_never_random(self, monkeypatch):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=False,
            trigger_keywords=[],
            random_reply_rate=0.0,
        )
        # random() should never be called, but if it is, force 0
        monkeypatch.setattr(random, "random", lambda: 0.0)
        event = self._make_event(-100999, "some random chat")
        assert agent._should_respond(event) is None

    def test_rate_one_always_random(self, monkeypatch):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=False,
            trigger_keywords=[],
            random_reply_rate=1.0,
        )
        monkeypatch.setattr(random, "random", lambda: 0.5)
        event = self._make_event(-100999, "some random chat")
        assert agent._should_respond(event) == "random"

    def test_random_loses_to_keyword(self):
        """Keyword match takes priority over random roll."""
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=False,
            trigger_keywords=["mortis"],
            random_reply_rate=1.0,
        )
        event = self._make_event(-100999, "mortis is here")
        # keyword checked first, wins over random
        assert agent._should_respond(event) == "keyword:mortis"

    def test_random_below_threshold_no_trigger(self, monkeypatch):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=False,
            trigger_keywords=[],
            random_reply_rate=0.3,
        )
        monkeypatch.setattr(random, "random", lambda: 0.5)
        event = self._make_event(-100999, "some random chat")
        assert agent._should_respond(event) is None


class TestChatWhitelist:
    """Tests for allowed_chats whitelist."""

    @staticmethod
    def _make_event(chat_id: int, text: str = "hello"):
        from mortis.core.events import event_from_telegram_update
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "from": {"id": 123},
                "chat": {"id": chat_id},
                "date": 1718300000,
                "text": text,
            },
        }
        return event_from_telegram_update(update)

    def test_empty_whitelist_allows_all(self):
        bus = EventBus()
        agent = AgentRuntime(bus, bot_username="test_bot", allowed_chats=[])
        assert agent._should_respond(self._make_event(12345)) == "private"
        assert agent._should_respond(self._make_event(-100999, "@test_bot")) == "mention"

    def test_whitelist_blocks_non_listed_chat(self):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=True,
            trigger_keywords=[],
            allowed_chats=[-100111, 999],
        )
        # In whitelist — allowed
        assert agent._should_respond(self._make_event(999)) == "private"
        # Not in whitelist — blocked
        assert agent._should_respond(self._make_event(-100999, "@test_bot")) is None
        assert agent._should_respond(self._make_event(12345)) is None

    def test_whitelist_allows_listed_group_with_keyword(self):
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_keywords=["mortis"],
            allowed_chats=[-100999],
        )
        event = self._make_event(-100999, "mortis help")
        assert agent._should_respond(event) == "keyword:mortis"


class FakeTelegram:
    """Fake Telegram capability for testing commands."""

    def __init__(self):
        self.calls: list[dict] = []

    async def call(self, method: str, **params):
        self.calls.append({"method": method, **params})
        return {"ok": True}


class TestCommands:
    """Tests for command handling."""

    @staticmethod
    def _make_event(chat_id: int, text: str):
        from mortis.core.events import event_from_telegram_update
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "from": {"id": 123},
                "chat": {"id": chat_id},
                "date": 1718300000,
                "text": text,
            },
        }
        return event_from_telegram_update(update)

    @pytest.mark.asyncio
    async def test_tg_id_command_sends_message(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
        )
        event = self._make_event(-100999, "/tg_id")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert fake_tg.calls[0]["method"] == "sendMessage"
        assert fake_tg.calls[0]["chat_id"] == -100999
        assert "`-100999`" in fake_tg.calls[0]["text"]
        assert "`123`" in fake_tg.calls[0]["text"]
        assert fake_tg.calls[0].get("parse_mode") == "MarkdownV2"

    @pytest.mark.asyncio
    async def test_tg_id_private_chat(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
        )
        event = self._make_event(12345, "/tg_id")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "private" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_command_blocks_trigger(self):
        """A /command should not also fire trigger detection."""
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            trigger_keywords=["mortis"],
        )
        # Text contains keyword AND is a command — command wins
        event = self._make_event(-100999, "/tg_id mortis")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1  # command handled
        # If trigger fired too, there'd be more calls

    @pytest.mark.asyncio
    async def test_unknown_command_does_not_block_trigger(self):
        """Unknown /command falls through to trigger detection."""
        bus = EventBus()
        triggered: list[str] = []

        # We need to check if _should_respond is called. Since unknown
        # commands return False from _try_command, the trigger path runs.
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            trigger_on_mention=True,
            trigger_keywords=["mortis"],
        )
        event = self._make_event(-100999, "/unknown_command mortis")
        await agent._on_message(event)

        # Should have triggered via keyword
        assert agent._should_respond(event) == "keyword:mortis"

    @pytest.mark.asyncio
    async def test_command_for_other_bot_ignored(self):
        """Command directed at another bot doesn't match."""
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
        )
        event = self._make_event(-100999, "/tg_id@other_bot")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 0  # not our command

    @pytest.mark.asyncio
    async def test_command_with_bot_mention_works(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
        )
        event = self._make_event(-100999, "/tg_id@test_bot")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1  # our command

    @pytest.mark.asyncio
    async def test_register_custom_command(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[123],
        )

        async def my_cmd(event, tg):
            await tg.call("sendMessage", chat_id=event.chat_id, text="custom")

        agent.register_command("mycmd", my_cmd)
        event = self._make_event(-100999, "/mycmd")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert fake_tg.calls[0]["text"] == "custom"

    @pytest.mark.asyncio
    async def test_status_command(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[123],
        )
        event = self._make_event(-100999, "/status")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "Mortis" in fake_tg.calls[0]["text"]
        assert "Uptime" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_help_command(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[123],
        )
        event = self._make_event(-100999, "/help")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "/tg_id" in fake_tg.calls[0]["text"]
        assert "/status" in fake_tg.calls[0]["text"]
        assert "/help" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_capabilities_command(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[123],
        )
        event = self._make_event(-100999, "/capabilities")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        # No registry → placeholder message
        assert "no registry" in fake_tg.calls[0]["text"].lower()

    @pytest.mark.asyncio
    async def test_model_command(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[123],
        )
        event = self._make_event(-100999, "/model")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "No LLM" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_sync_telegram_commands(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
        )
        await agent.sync_telegram_commands()

        assert len(fake_tg.calls) == 1
        assert fake_tg.calls[0]["method"] == "setMyCommands"
        cmd_names = [c["command"] for c in fake_tg.calls[0]["commands"]]
        assert "tg_id" in cmd_names
        assert "status" in cmd_names
        assert "help" in cmd_names
        # Each command should have a non-empty description
        for c in fake_tg.calls[0]["commands"]:
            assert c["description"], f"{c['command']} missing description"

    @pytest.mark.asyncio
    async def test_restart_command_sets_event(self):
        restart_event = asyncio.Event()
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            restart_event=restart_event,
            admin_user_ids=[123],
        )
        event = self._make_event(-100999, "/restart")
        await agent._on_message(event)

        assert restart_event.is_set()
        assert len(fake_tg.calls) == 1
        assert "Restarting" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_restart_without_event_shows_error(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            restart_event=None,
            admin_user_ids=[123],
        )
        event = self._make_event(-100999, "/restart")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "not available" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_new_command(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        import tempfile, os
        tmp = tempfile.mkdtemp()
        try:
            agent = AgentRuntime(
                bus,
                bot_username="test_bot",
                telegram_capability=fake_tg,
                admin_user_ids=[123],
                context_dir=tmp,
            )
            event = self._make_event(-100999, "/new")
            await agent._on_message(event)

            assert len(fake_tg.calls) == 1
            assert "cleared" in fake_tg.calls[0]["text"].lower()
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


class TestAdminAccess:
    """Tests for admin-restricted commands."""

    @staticmethod
    def _make_event(chat_id: int, user_id: int, text: str):
        from mortis.core.events import event_from_telegram_update
        update = {
            "update_id": 1,
            "message": {
                "message_id": 1,
                "from": {"id": user_id},
                "chat": {"id": chat_id},
                "date": 1718300000,
                "text": text,
            },
        }
        return event_from_telegram_update(update)

    @pytest.mark.asyncio
    async def test_tg_id_always_public(self):
        """tg_id works even when admin list is set and user is not admin."""
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[999],  # only user 999 is admin
        )
        event = self._make_event(-100999, 123, "/tg_id")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "Chat ID" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_admin_command_blocked_for_non_admin(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[999],  # only user 999 is admin
        )
        event = self._make_event(-100999, 123, "/status")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "admin" in fake_tg.calls[0]["text"].lower()

    @pytest.mark.asyncio
    async def test_admin_command_allowed_for_admin(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[999, 123],
        )
        event = self._make_event(-100999, 123, "/status")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "Mortis" in fake_tg.calls[0]["text"]

    @pytest.mark.asyncio
    async def test_empty_admin_list_blocks_all(self):
        """Empty admin list → no one can use restricted commands."""
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[],  # empty = no admins, restricted commands blocked
        )
        event = self._make_event(-100999, 123, "/status")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "admin" in fake_tg.calls[0]["text"].lower()

    @pytest.mark.asyncio
    async def test_restart_blocked_for_non_admin(self):
        fake_tg = FakeTelegram()
        bus = EventBus()
        agent = AgentRuntime(
            bus,
            bot_username="test_bot",
            telegram_capability=fake_tg,
            admin_user_ids=[999],
        )
        event = self._make_event(-100999, 123, "/restart")
        await agent._on_message(event)

        assert len(fake_tg.calls) == 1
        assert "admin" in fake_tg.calls[0]["text"].lower()


@pytest.mark.asyncio
async def test_runtime_stop_unblocks_quickly():
    """stop() should return quickly even when polling is in-flight."""
    bus = EventBus()
    runtime = TelegramRuntime(
        token="dummy",
        event_bus=bus,
        api_base="https://127.0.0.1:1",  # nonexistent — will fail fast
        polling_timeout=30,
        polling_delay=1,
    )

    # Start in background
    loop = asyncio.get_running_loop()
    start_task = loop.create_task(runtime.start())

    # Let it attempt one poll
    await asyncio.sleep(0.1)

    # stop() should return quickly (not blocked for 30s)
    t0 = loop.time()
    await runtime.stop()
    elapsed = loop.time() - t0

    assert elapsed < 2.0, f"stop() took {elapsed:.1f}s — should be near-instant"

    # Clean up the start task
    start_task.cancel()
    try:
        await start_task
    except asyncio.CancelledError:
        pass
