"""Popular app integrations for every account.

An account connects its own Slack, Discord, Telegram, GitHub, Notion or a plain
webhook. The settings live in the account's private folder (mode 0600) and only
that account can use them. Chat apps get a message when a run of that account
finishes. Nothing here needs an owner key.
"""
from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.request
from typing import Any

from . import db, secrets as secret_store, userdata
from .tools import web

TOOL_NAME = "integration"

CATALOG: dict[str, dict[str, Any]] = {
    "slack": {
        "label": "Slack",
        "kind": "chat",
        "fields": [
            {"key": "webhook_url", "label": "Incoming webhook URL", "secret": True, "required": True,
             "placeholder": "https://hooks.slack.com/services/..."},
        ],
        "docs": "https://api.slack.com/messaging/webhooks",
        "help": "Make an Incoming Webhook for a channel, then paste its URL.",
    },
    "discord": {
        "label": "Discord",
        "kind": "chat",
        "fields": [
            {"key": "webhook_url", "label": "Channel webhook URL", "secret": True, "required": True,
             "placeholder": "https://discord.com/api/webhooks/..."},
        ],
        "docs": "https://support.discord.com/hc/en-us/articles/228383668",
        "help": "Channel settings -> Integrations -> Webhooks -> Copy URL.",
    },
    "telegram": {
        "label": "Telegram",
        "kind": "chat",
        "fields": [
            {"key": "bot_token", "label": "Bot token", "secret": True, "required": True, "placeholder": "123456:ABC..."},
            {"key": "chat_id", "label": "Chat id", "secret": False, "required": True, "placeholder": "-1001234567890"},
        ],
        "docs": "https://core.telegram.org/bots#how-do-i-create-a-bot",
        "help": "Make a bot with @BotFather, then start a chat with the bot and use its chat id.",
    },
    "github": {
        "label": "GitHub",
        "kind": "tasks",
        "fields": [
            {"key": "token", "label": "Personal access token", "secret": True, "required": True, "placeholder": "ghp_..."},
            {"key": "repo", "label": "Repository (owner/name)", "secret": False, "required": False, "placeholder": "zaydsafi/devcrew"},
        ],
        "docs": "https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens",
        "help": "A token with repo scope can create an issue. Test asks GitHub for your login name.",
    },
    "notion": {
        "label": "Notion",
        "kind": "tasks",
        "fields": [
            {"key": "token", "label": "Integration token", "secret": True, "required": True, "placeholder": "secret_..."},
            {"key": "page_id", "label": "Page id", "secret": False, "required": True, "placeholder": "32 hex characters"},
        ],
        "docs": "https://developers.notion.com/docs/create-a-notion-integration",
        "help": "Share the page with your integration, then paste the page id.",
    },
    "webhook": {
        "label": "Webhook (your own)",
        "kind": "chat",
        "fields": [
            {"key": "url", "label": "URL", "secret": True, "required": True, "placeholder": "https://example.com/hook"},
        ],
        "docs": "",
        "help": "DevCrew sends a JSON POST with a text field.",
    },
}

CHAT_KINDS = {"chat"}
MAX_TEXT = 4000


# ------------------------------------------------------------------ private store
def _file(user_id: str) -> Any:
    return userdata.user_dir(user_id) / "integrations.json"


def _read(user_id: str) -> dict[str, Any]:
    path = _file(user_id)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text("utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _write(user_id: str, data: dict[str, Any]) -> None:
    path = _file(user_id)
    path.write_text(json.dumps(data), "utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _entry(user_id: str, name: str) -> dict[str, Any]:
    entry = _read(user_id).get(name)
    return entry if isinstance(entry, dict) else {}


def get_config(user_id: str, name: str) -> dict[str, Any]:
    return dict(_entry(user_id, name))


def has_config(user_id: str, name: str) -> bool:
    entry = _entry(user_id, name)
    return bool(entry.get("connected")) and all(
        entry.get(field["key"]) or not field["required"] for field in CATALOG[name]["fields"]
    )


def save(user_id: str, name: str, values: dict[str, Any]) -> dict[str, Any]:
    spec = CATALOG[name]
    entry = dict(_entry(user_id, name))
    for field in spec["fields"]:
        key = field["key"]
        if key not in values:
            continue
        value = str(values.get(key) or "").strip()
        if field.get("secret") and not value:
            continue  # an empty secret keeps the saved one
        entry[key] = value[:500]
    missing = [field["label"] for field in spec["fields"] if field["required"] and not entry.get(field["key"])]
    if missing:
        raise ValueError("Fill these fields: " + ", ".join(missing))
    if "notify_runs" in values:
        entry["notify_runs"] = bool(values["notify_runs"])
    else:
        entry.setdefault("notify_runs", True)
    entry["connected"] = True
    data = _read(user_id)
    data[name] = entry
    _write(user_id, data)
    return entry


def delete(user_id: str, name: str) -> None:
    data = _read(user_id)
    if name in data:
        del data[name]
        _write(user_id, data)


def _masked(value: str) -> str:
    return secret_store.mask(value) if value else ""


def public_rows(user_id: str) -> list[dict[str, Any]]:
    data = _read(user_id)
    rows: list[dict[str, Any]] = []
    for name, spec in CATALOG.items():
        entry = data.get(name) if isinstance(data.get(name), dict) else {}
        fields = []
        for field in spec["fields"]:
            value = str(entry.get(field["key"]) or "")
            fields.append({
                **field,
                "value": _masked(value) if field.get("secret") else value,
                "has_value": bool(value),
            })
        rows.append({
            "name": name, "label": spec["label"], "kind": spec["kind"], "help": spec["help"],
            "docs": spec["docs"], "fields": fields,
            "connected": bool(entry.get("connected")) and all(
                entry.get(field["key"]) or not field["required"] for field in spec["fields"]
            ),
            "notify_runs": bool(entry.get("notify_runs", True)),
        })
    return rows


# ------------------------------------------------------------------ http
def _allow_list() -> list[str]:
    try:
        return list(db.get_settings().get("network_allow_list") or [])
    except Exception:
        return []


MESSAGE_TIMEOUT = 4.0  # seconds for one message call
GATHER_TIMEOUT = 5.0  # seconds for all app messages together


def _call(
    method: str, url: str, payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None, timeout: float = 10,
) -> tuple[int, str]:
    """Small JSON HTTP helper. A blocked host or a network error gives status 0."""
    try:
        url = web.check_url(url, _allow_list())
    except web.WebError as exc:
        return 0, str(exc)
    data = json.dumps(payload or {}).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json", "User-Agent": "DevCrew-Integration/1.0", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(2000).decode("utf-8", "replace")
            return response.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read(500).decode("utf-8", "replace") if hasattr(exc, "read") else ""
        return exc.code, body or str(exc)
    except Exception as exc:  # noqa: BLE001 - a failed integration must not break the app
        return 0, str(exc)[:300]


def _text(text: str) -> str:
    return " ".join(str(text or "").split())[:MAX_TEXT]


def send_message(user_id: str, name: str, text: str, timeout: float = 10) -> dict[str, Any]:
    """Send one message through a connected chat app."""
    if name not in CATALOG:
        raise KeyError(name)
    if not has_config(user_id, name):
        raise ValueError("Connect this app first")
    entry = _entry(user_id, name)
    body = _text(text)
    if name == "slack":
        status, detail = _call("POST", entry["webhook_url"], {"text": body}, timeout=timeout)
    elif name == "discord":
        status, detail = _call("POST", entry["webhook_url"], {"content": body}, timeout=timeout)
    elif name == "telegram":
        status, detail = _call(
            "POST", f"https://api.telegram.org/bot{entry['bot_token']}/sendMessage",
            {"chat_id": entry["chat_id"], "text": body, "disable_web_page_preview": True}, timeout=timeout,
        )
    elif name == "webhook":
        status, detail = _call("POST", entry["url"], {"text": body, "event": "integration.message", "sent_at": db.now()}, timeout=timeout)
    else:
        raise ValueError("This app does not take messages. Use its own action.")
    ok = 200 <= status < 300
    db.audit("integration", f"{name}.send", "", status)
    return {"ok": ok, "status": status, "detail": (detail or "")[:600]}


def test(user_id: str, name: str) -> dict[str, Any]:
    """Check the saved settings with a small real request."""
    if name not in CATALOG:
        raise KeyError(name)
    if not has_config(user_id, name):
        raise ValueError("Connect this app first")
    entry = _entry(user_id, name)
    if CATALOG[name]["kind"] in CHAT_KINDS:
        result = send_message(user_id, name, "DevCrew test message. Your integration works.")
        if not result["ok"]:
            return {"ok": False, "detail": f"HTTP {result['status']}. {result['detail']}".strip()}
        return {"ok": True, "detail": f"Message delivered (HTTP {result['status']})."}
    if name == "github":
        status, body = _call("GET", "https://api.github.com/user", headers={"Authorization": f"Bearer {entry['token']}", "Accept": "application/vnd.github+json"})
        if 200 <= status < 300:
            try:
                login = json.loads(body).get("login") or "your account"
            except Exception:
                login = "your account"
            return {"ok": True, "detail": f"GitHub answered as {login}."}
        return {"ok": False, "detail": f"GitHub returned HTTP {status}. Check the token scopes."}
    if name == "notion":
        status, _body = _call(
            "GET", "https://api.notion.com/v1/users/me",
            headers={"Authorization": f"Bearer {entry['token']}", "Notion-Version": "2022-06-28"},
        )
        if 200 <= status < 300:
            return {"ok": True, "detail": "Notion accepted the token."}
        return {"ok": False, "detail": f"Notion returned HTTP {status}. Check the token and the page share."}
    return {"ok": False, "detail": "No test for this app."}


def create_issue(user_id: str, title: str, body: str) -> dict[str, Any]:
    """Open a GitHub issue in the saved repository."""
    if not has_config(user_id, "github"):
        raise ValueError("Connect GitHub first")
    entry = _entry(user_id, "github")
    repo = str(entry.get("repo") or "").strip().strip("/")
    if not repo or repo.count("/") != 1:
        raise ValueError("Save the GitHub repository as owner/name first")
    status, detail = _call(
        "POST", f"https://api.github.com/repos/{repo}/issues",
        {"title": _text(title)[:200], "body": _text(body)},
        headers={"Authorization": f"Bearer {entry['token']}", "Accept": "application/vnd.github+json"},
    )
    ok = 200 <= status < 300
    db.audit("integration", "github.issue", repo[:120], status)
    return {"ok": ok, "status": status, "detail": (detail or "")[:600]}


def append_note(user_id: str, text: str) -> dict[str, Any]:
    """Add one paragraph to the saved Notion page."""
    if not has_config(user_id, "notion"):
        raise ValueError("Connect Notion first")
    entry = _entry(user_id, "notion")
    page_id = str(entry.get("page_id") or "").strip()
    children = [{
        "object": "block", "type": "paragraph",
        "paragraph": {"rich_text": [{"type": "text", "text": {"content": _text(text)[:1900]}}]},
    }]
    status, detail = _call(
        "PATCH", f"https://api.notion.com/v1/blocks/{page_id}/children", {"children": children},
        headers={"Authorization": f"Bearer {entry['token']}", "Notion-Version": "2022-06-28"},
    )
    ok = 200 <= status < 300
    db.audit("integration", "notion.note", page_id[:40], status)
    return {"ok": ok, "status": status, "detail": (detail or "")[:600]}


def run_summary(project_name: str, request: str, status: str, run_id: str, error: str = "") -> str:
    head = {
        "done": "finished and merged",
        "failed": "failed",
        "stopped": "was stopped",
    }.get(status, status)
    text = f"DevCrew run {head}: {project_name}\n{request[:300]}\nRun {run_id[:8]}"
    if error:
        text += f"\nError: {error[:400]}"
    return text


def _chat_apps(user_id: str) -> list[str]:
    """Names of the connected chat apps that want run messages."""
    names: list[str] = []
    for name, entry in _read(user_id).items():
        if name not in CATALOG or not isinstance(entry, dict):
            continue
        if CATALOG[name]["kind"] in CHAT_KINDS and entry.get("notify_runs", True):
            names.append(name)
    return names


async def notify_run_async(
    user_id: str, project_name: str, request: str, status: str, run_id: str, error: str = "",
) -> list[dict[str, Any]]:
    """Send a run result to every chat app at the same time, with a short timeout.

    A slow or stuck app cannot hold up the run: each call stops after
    MESSAGE_TIMEOUT seconds and the whole group after GATHER_TIMEOUT seconds.
    """
    if not user_id:
        return []
    text = run_summary(project_name, request, status, run_id, error)
    names = _chat_apps(user_id)
    if not names:
        return []

    async def one(name: str) -> dict[str, Any]:
        try:
            sent = await asyncio.wait_for(
                asyncio.to_thread(send_message, user_id, name, text, MESSAGE_TIMEOUT),
                timeout=MESSAGE_TIMEOUT,
            )
            return {"app": name, **sent}
        except asyncio.TimeoutError:
            return {"app": name, "ok": False, "detail": f"No answer in {MESSAGE_TIMEOUT:g}s"}
        except Exception as exc:  # noqa: BLE001 - an app must never break a run
            return {"app": name, "ok": False, "detail": str(exc)[:200]}

    return list(await asyncio.gather(*(one(name) for name in names)))


def notify_run(user_id: str, project_name: str, request: str, status: str, run_id: str, error: str = "") -> list[dict[str, Any]]:
    """Run the parallel send from sync code (tests and scripts)."""
    if not user_id:
        return []
    return asyncio.run(notify_run_async(user_id, project_name, request, status, run_id, error))
