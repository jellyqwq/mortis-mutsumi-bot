"""JSONL event store — append-only persistence for all Telegram updates.

Every event is written as one JSON line to a date-partitioned file:
    data/updates/YYYY/MM/DD.jsonl

This is the "fact store" — 100% retention, never modified.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from mortis.core.events import Event

logger = logging.getLogger(__name__)


class JsonlStore:
    """Append-only JSONL store for events.

    Thread-safe for a single writer (async cooperative multitasking
    handles this via asyncio — only one coroutine appends at a time).
    """

    def __init__(self, base_dir: str | Path = "data/updates") -> None:
        self._base_dir = Path(base_dir)

    def _file_path(self, timestamp: datetime | None = None) -> Path:
        """Get the JSONL file path for a given timestamp (default: now)."""
        dt = timestamp or datetime.now(timezone.utc)
        return self._base_dir / str(dt.year) / f"{dt.month:02d}" / f"{dt.day:02d}.jsonl"

    async def append(self, event: Event) -> None:
        """Append an event to the appropriate date-partitioned JSONL file."""
        file_path = self._file_path(event.timestamp)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        line = event.model_dump_json()
        with open(file_path, "a") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())

        logger.debug("Event %s written to %s", event.event_id, file_path)

    def read(
        self,
        date: str | None = None,
        chat_id: int | None = None,
    ):
        """Read events from JSONL files.

        Args:
            date: ISO date string like "2026-06-18". If None, reads today.
            chat_id: If set, filter by chat_id.

        Yields:
            Event objects.
        """
        if date:
            try:
                dt = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                logger.warning("Invalid date format: %s, expected YYYY-MM-DD", date)
                return
        else:
            dt = datetime.now(timezone.utc)

        file_path = self._file_path(dt)
        if not file_path.exists():
            logger.info("No JSONL file for %s", dt.date())
            return

        with open(file_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = Event.model_validate_json(line)
                    if chat_id is not None and event.chat_id != chat_id:
                        continue
                    yield event
                except Exception:
                    logger.exception("Failed to parse JSONL line")
                    continue
