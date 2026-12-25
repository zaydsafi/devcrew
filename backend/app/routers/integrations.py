"""App integrations for every account (Slack, Discord, Telegram, GitHub, Notion, webhook)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

from .. import integrations, security

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


def _user_id(request: Request) -> str:
    user = getattr(request.state, "user", None) or security.LOCAL_USER
    return str(user.get("id") or "local")


def _name(app: str) -> str:
    app = (app or "").strip().lower()
    if app not in integrations.CATALOG:
        raise HTTPException(404, "Unknown app")
    return app


@router.get("")
def list_integrations(request: Request) -> dict[str, Any]:
    return {
        "apps": integrations.public_rows(_user_id(request)),
        "actions": ["message", "issue", "note"],
    }


@router.put("/{app}")
def save_integration(app: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    name = _name(app)
    try:
        integrations.save(_user_id(request), name, body)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    row = next(item for item in integrations.public_rows(_user_id(request)) if item["name"] == name)
    return row


@router.delete("/{app}")
def remove_integration(app: str, request: Request) -> dict[str, Any]:
    integrations.delete(_user_id(request), _name(app))
    return {"ok": True}


@router.post("/{app}/test")
def test_integration(app: str, request: Request) -> dict[str, Any]:
    name = _name(app)
    try:
        return integrations.test(_user_id(request), name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/{app}/message")
def send_message(app: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    name = _name(app)
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "Write a message first")
    try:
        return integrations.send_message(_user_id(request), name, text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/github/issue")
def github_issue(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    title = str(body.get("title") or "").strip()
    if not title:
        raise HTTPException(400, "Give the issue a title")
    try:
        return integrations.create_issue(_user_id(request), title, str(body.get("body") or ""))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/notion/note")
def notion_note(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    text = str(body.get("text") or "").strip()
    if not text:
        raise HTTPException(400, "Write the note text first")
    try:
        return integrations.append_note(_user_id(request), text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
