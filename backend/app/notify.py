"""Notifications and outbound webhooks for important run events."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import urllib.request

from . import db
from .events import bus


async def push(project_id: str, level: str, message: str) -> dict:
    """Save a notification and tell connected browsers about it."""
    row = {
        "id": db.new_id(), "project_id": project_id or "", "level": level if level in ("info", "ok", "warn", "error") else "info",
        "message": message[:500], "read": 0, "created_at": db.now(),
    }
    db.insert("notifications", row)
    channel = f"project:{project_id}" if project_id else "global"
    await bus.publish(channel, "notification", row)
    return row


def _send(url: str, payload: dict, event_type: str) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "DevCrew-Webhook/1.0", "X-DevCrew-Event": event_type},
    )
    try:
        with urllib.request.urlopen(request, timeout=4) as response:
            return response.status, ""
    except Exception as exc:  # noqa: BLE001 - a webhook must never break a run
        return 0, str(exc)[:300]


async def dispatch_webhooks(event_type: str, payload: dict) -> None:
    """POST an event to every enabled webhook that subscribes to it."""
    rows = db.query("SELECT url, events FROM webhooks WHERE enabled = 1")
    matching: list[str] = []
    for row in rows:
        events = {item.strip() for item in str(row.get("events") or "*").split(",") if item.strip()}
        if "*" in events or event_type in events or event_type.split(".")[0] in events:
            matching.append(row["url"])
    if not matching:
        return
    body = {"event": event_type, "data": payload, "sent_at": db.now()}
    results = await asyncio.gather(*(asyncio.to_thread(_send, url, body, event_type) for url in matching))
    for url, (status, error) in zip(matching, results):
        # Keep one short audit line per delivery attempt. Never log the full payload.
        if status == 0:
            db.audit("webhook", "webhook.failed", url[:200], 0)


def sign(secret: str, data: bytes) -> str:
    """Optional helper for tests and receivers: HMAC-SHA256 hex signature."""
    return hmac.new(secret.encode("utf-8"), data, hashlib.sha256).hexdigest()
