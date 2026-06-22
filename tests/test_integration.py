"""Integration test: full pipeline Event → EventBus → Stores."""

import tempfile
import os

import pytest

from mortis.core.eventbus import EventBus
from mortis.core.events import Event, EventType, event_from_telegram_update
from mortis.storage.jsonl_store import JsonlStore
from mortis.storage.sqlite_store import SqliteStore


@pytest.mark.asyncio
async def test_full_pipeline():
    """A message update flows through EventBus → JSONL + SQLite."""
    tmp = tempfile.mkdtemp()
    sqlite_path = os.path.join(tmp, "test.db")

    bus = EventBus()
    jsonl_store = JsonlStore(tmp)
    sqlite_store = SqliteStore(sqlite_path)

    # Subscribe stores to all events (wildcard)
    received_jsonl: list[Event] = []

    async def to_jsonl(event: Event):
        await jsonl_store.append(event)
        received_jsonl.append(event)

    bus.subscribe(to_jsonl, None)
    bus.subscribe(lambda e: sqlite_store.insert_message(e), None)

    # Simulate a Telegram message update
    update = {
        "update_id": 8901,
        "message": {
            "message_id": 100,
            "from": {"id": 42, "first_name": "Test"},
            "chat": {"id": -100999, "type": "group"},
            "text": "hello mortis",
            "date": 1718300000,
        },
    }
    event = event_from_telegram_update(update)

    # Publish through the bus
    await bus.publish(event)

    # Verify JSONL
    assert len(received_jsonl) == 1
    assert received_jsonl[0].text == "hello mortis"

    # Read back from JSONL
    events_from_disk = list(jsonl_store.read())
    assert len(events_from_disk) == 1
    assert events_from_disk[0].chat_id == -100999

    # Verify SQLite
    recent = await sqlite_store.get_recent_messages(-100999)
    assert len(recent) == 1
    assert recent[0]["text"] == "hello mortis"

    # Verify FTS search
    results = await sqlite_store.search("mortis")
    assert len(results) == 1

    await sqlite_store.close()

    # Cleanup
    import shutil
    shutil.rmtree(tmp)
