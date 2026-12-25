"""Devices (phone or computer) that a user lets an agent use.

A user adds a device and gets a token once. The device sends that token to
`/api/devices/poll` and receives the commands that the user or an agent queued
for it. An agent may queue a command only when the user turned the device
permission on. The app does not ship a phone app; any client that can send an
HTTP request works as a device.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import HTTPException

from . import db

TOKEN_PREFIX = "dv_"
ALLOWED_ACTIONS = {"open_url", "show_message", "screenshot", "read_page", "click", "notify"}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _token() -> str:
    import secrets as _secrets

    return TOKEN_PREFIX + _secrets.token_urlsafe(24)


def public(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row.get("id", ""), "name": row.get("name", ""), "kind": row.get("kind", "phone"),
        "allowed": bool(row.get("allowed", 0)), "last_seen": row.get("last_seen") or "",
        "created_at": row.get("created_at", ""),
    }


def create_device(user_id: str, name: str, kind: str) -> tuple[dict[str, Any], str]:
    token = _token()
    row = {
        "id": f"dev-{db.new_id()[:10]}", "user_id": user_id, "name": name.strip()[:60] or "My device",
        "kind": kind if kind in ("phone", "computer") else "phone",
        "token_hash": _hash(token), "allowed": 0, "last_seen": "", "created_at": db.now(),
    }
    db.insert("devices", row)
    return public(row), token


def list_devices(user_id: str) -> list[dict[str, Any]]:
    return [public(row) for row in db.query(
        "SELECT * FROM devices WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
    )]


def get_device(user_id: str, device_id: str) -> dict[str, Any]:
    row = db.query_one("SELECT * FROM devices WHERE id = ? AND user_id = ?", (device_id, user_id))
    if not row:
        raise HTTPException(404, "Device not found")
    return row


def update_device(user_id: str, device_id: str, values: dict[str, Any]) -> dict[str, Any]:
    get_device(user_id, device_id)
    clean: dict[str, Any] = {}
    if "name" in values and str(values["name"]).strip():
        clean["name"] = str(values["name"]).strip()[:60]
    if "allowed" in values:
        clean["allowed"] = 1 if values["allowed"] else 0
    if clean:
        db.update("devices", device_id, clean)
    return public(get_device(user_id, device_id))


def delete_device(user_id: str, device_id: str) -> None:
    get_device(user_id, device_id)
    db.execute("DELETE FROM device_commands WHERE device_id = ?", (device_id,))
    db.execute("DELETE FROM devices WHERE id = ?", (device_id,))


def allowed_devices(user_id: str) -> list[dict[str, Any]]:
    """Devices of one account that the user let an agent use."""
    return [public(row) for row in db.query(
        "SELECT * FROM devices WHERE user_id = ? AND allowed = 1 ORDER BY created_at", (user_id,)
    )]


def queue_command(
    user_id: str, device_id: str, action: str, args: dict[str, Any] | None = None, run_id: str = ""
) -> dict[str, Any]:
    """Queue one command. The user must have turned the device permission on."""
    device = get_device(user_id, device_id)
    if not device.get("allowed"):
        raise HTTPException(403, "The user did not give the agent permission for this device")
    action = (action or "").strip()
    if action not in ALLOWED_ACTIONS:
        raise HTTPException(400, f"Action must be one of: {', '.join(sorted(ALLOWED_ACTIONS))}")
    row = {
        "id": f"cmd-{db.new_id()[:10]}", "device_id": device_id, "action": action,
        "args": json.dumps(args or {}), "status": "queued", "result": "",
        "created_at": db.now(), "delivered_at": "", "run_id": run_id or "",
    }
    db.insert("device_commands", row)
    return {**row, "args": args or {}}


def wait_for_result(command_id: str, timeout_seconds: float = 20.0) -> dict[str, Any] | None:
    """Wait until the device reports, or return None when the time runs out."""
    import time

    deadline = time.monotonic() + max(0.0, float(timeout_seconds))
    while True:
        row = db.query_one("SELECT * FROM device_commands WHERE id = ?", (command_id,))
        if row:
            row = dict(row)
            if row.get("status") == "done":
                return row
            if time.monotonic() >= deadline:
                return row
        elif time.monotonic() >= deadline:
            return None
        time.sleep(0.4)


def device_for_token(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    row = db.query_one("SELECT * FROM devices WHERE token_hash = ?", (_hash(token),))
    if row:
        db.update("devices", row["id"], {"last_seen": db.now()})
    return row


def poll(token: str) -> dict[str, Any]:
    device = device_for_token(token)
    if not device:
        raise HTTPException(401, "Unknown device token")
    rows = db.query(
        "SELECT * FROM device_commands WHERE device_id = ? AND status = 'queued' ORDER BY created_at LIMIT 20",
        (device["id"],),
    )
    commands = []
    for row in rows:
        try:
            args = json.loads(row.get("args") or "{}")
        except Exception:
            args = {}
        commands.append({"id": row["id"], "action": row["action"], "args": args, "created_at": row["created_at"]})
        db.update("device_commands", row["id"], {"status": "delivered", "delivered_at": db.now()})
    return {"device": public(device), "commands": commands}


def finish(token: str, command_id: str, result: str) -> dict[str, Any]:
    device = device_for_token(token)
    if not device:
        raise HTTPException(401, "Unknown device token")
    row = db.query_one("SELECT * FROM device_commands WHERE id = ? AND device_id = ?", (command_id, device["id"]))
    if not row:
        raise HTTPException(404, "Command not found")
    db.update("device_commands", command_id, {"status": "done", "result": str(result or "")[:4000]})
    return {"ok": True}
