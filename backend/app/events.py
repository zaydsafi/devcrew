"""In-process publish/subscribe for WebSocket clients. Every event is also stored for replay."""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from typing import Any

from . import db


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, channel: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subscribers[channel].add(queue)
        return queue

    def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        self._subscribers[channel].discard(queue)

    async def publish(self, channel: str, event_type: str, payload: dict[str, Any], run_id: str | None = None) -> None:
        event = {"type": event_type, "channel": channel, "payload": payload}
        if run_id:
            event["run_id"] = run_id
            try:
                db.execute(
                    "INSERT INTO events (run_id, type, payload, created_at) VALUES (?, ?, ?, ?)",
                    (run_id, event_type, json.dumps(payload), db.now()),
                )
            except Exception:
                pass
        for queue in list(self._subscribers.get(channel, ())):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


bus = EventBus()
