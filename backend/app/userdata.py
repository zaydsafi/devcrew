"""Private data for each account: model keys, storage use and preferences.

Every account has a private folder under `<data>/users/<id>`. The folder holds
the account's own model provider keys and its preferences. Only the owner reads
it. Files are written with mode 0600 and the folder with mode 0700.

A plan gives a team a storage limit in megabytes. The storage check counts the
project folders of the team plus the private folders of its accounts.
"""
from __future__ import annotations

import json
import os
import re
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from . import db, plans, secrets
from .config import SKIP_DIRS, data_dir

# The account of the current request. Background work copies this value.
CURRENT_USER: ContextVar[str] = ContextVar("devcrew_current_user", default="")

MAX_SCAN_FILES = 40_000


def set_current_user(user_id: str | None) -> None:
    CURRENT_USER.set(str(user_id or ""))


def current_user_id() -> str:
    return CURRENT_USER.get()


def safe_id(user_id: str | None) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "", str(user_id or ""))[:64] or "local"


def user_dir(user_id: str | None) -> Path:
    path = data_dir() / "users" / safe_id(user_id)
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


# ------------------------------------------------------------------ model keys
def _providers_file(user_id: str | None) -> Path:
    return user_dir(user_id) / "providers.json"


def _read_private(user_id: str | None) -> dict[str, Any]:
    path = _providers_file(user_id)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text("utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _write_private(user_id: str | None, data: dict[str, Any]) -> None:
    path = _providers_file(user_id)
    path.write_text(json.dumps(data, indent=1), "utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def set_provider_key(user_id: str | None, provider: str, key: str, base_url: str = "") -> None:
    data = _read_private(user_id)
    entry = data.get(provider) if isinstance(data.get(provider), dict) else {}
    entry["key"] = key.strip()
    entry["base_url"] = base_url.strip().rstrip("/")
    data[provider] = entry
    _write_private(user_id, data)


def delete_provider_key(user_id: str | None, provider: str) -> None:
    data = _read_private(user_id)
    if provider in data:
        del data[provider]
        _write_private(user_id, data)


def provider_key(user_id: str | None, provider: str) -> str:
    if not user_id:
        return ""
    entry = _read_private(user_id).get(provider)
    if isinstance(entry, dict):
        return str(entry.get("key") or "")
    return ""


def provider_base(user_id: str | None, provider: str) -> str:
    if not user_id:
        return ""
    entry = _read_private(user_id).get(provider)
    if isinstance(entry, dict):
        return str(entry.get("base_url") or "")
    return ""


def provider_rows(user_id: str | None) -> list[dict[str, Any]]:
    """Every provider with this account's own key, masked. No key value leaves."""
    from .providers import registry

    keys = _read_private(user_id)
    rows: list[dict[str, Any]] = []
    for name, config in registry.PROVIDERS.items():
        entry = keys.get(name) if isinstance(keys.get(name), dict) else {}
        key = str(entry.get("key") or "")
        rows.append({
            "name": name,
            "label": config["label"],
            "base_url": str(entry.get("base_url") or ""),
            "key_url": config["key_url"],
            "needs_key": config.get("needs_key", True),
            "has_key": bool(key),
            "key_hint": secrets.mask(key),
        })
    return rows


def preferences(user_id: str | None) -> dict[str, str]:
    data = _read_private(user_id)
    pref = data.get("_preferences")
    if not isinstance(pref, dict):
        return {"provider": "", "model": ""}
    return {"provider": str(pref.get("provider") or ""), "model": str(pref.get("model") or "")}


def offline_mode(user_id: str | None) -> bool:
    """True when the account asked for local models only."""
    if not user_id:
        return False
    pref = _read_private(user_id).get("_preferences")
    return bool(isinstance(pref, dict) and pref.get("offline"))


def set_preferences(user_id: str | None, provider: str = "", model: str = "") -> dict[str, str]:
    data = _read_private(user_id)
    previous = data.get("_preferences") if isinstance(data.get("_preferences"), dict) else {}
    data["_preferences"] = {
        "provider": provider.strip(),
        "model": model.strip(),
        "offline": bool(previous.get("offline")),
    }
    _write_private(user_id, data)
    return preferences(user_id)


def set_offline_mode(user_id: str | None, flag: bool) -> bool:
    """Save the account's choice: local models only, or allow cloud models."""
    data = _read_private(user_id)
    previous = data.get("_preferences") if isinstance(data.get("_preferences"), dict) else {}
    data["_preferences"] = {
        "provider": str(previous.get("provider") or ""),
        "model": str(previous.get("model") or ""),
        "offline": bool(flag),
    }
    _write_private(user_id, data)
    return bool(flag)


# ------------------------------------------------------------------ storage
def folder_bytes(path: str | Path, limit: int = MAX_SCAN_FILES) -> int:
    """Size of a folder in bytes. Heavy build and cache folders are skipped."""
    root = Path(path)
    total = 0
    seen = 0
    try:
        for entry in root.rglob("*"):
            if entry.is_symlink():
                continue
            if any(part in SKIP_DIRS for part in entry.parts):
                continue
            seen += 1
            if seen > limit:
                break
            if entry.is_file():
                try:
                    total += entry.stat().st_size
                except OSError:
                    continue
    except (OSError, RuntimeError):
        return total
    return total


def team_projects(team_id: str) -> list[dict[str, Any]]:
    return [dict(row) for row in db.query(
        "SELECT id, name, path FROM projects WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?",
        (team_id,),
    )]


def team_folder(team_id: str) -> Path:
    path = data_dir() / "teams" / safe_id(team_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def team_storage(team_id: str) -> dict[str, Any]:
    projects = [
        {"id": row["id"], "name": row["name"], "bytes": folder_bytes(row["path"]) if row["path"] else 0}
        for row in team_projects(team_id)
    ]
    project_bytes = sum(item["bytes"] for item in projects)
    accounts = db.query(
        "SELECT id, username FROM users WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team_id,)
    )
    user_bytes = 0
    account_rows = []
    for row in accounts:
        size = folder_bytes(user_dir(row["id"]))
        user_bytes += size
        account_rows.append({"id": row["id"], "username": row["username"], "bytes": size})
    own = folder_bytes(team_folder(team_id))
    total = project_bytes + user_bytes + own
    limit_mb = plans.limits(team_id).get("storage_mb")
    limit_bytes = int(limit_mb) * 1024 * 1024 if limit_mb else None
    projects.sort(key=lambda item: item["bytes"], reverse=True)
    return {
        "team_id": team_id,
        "plan": plans.limits(team_id)["label"],
        "limit_mb": limit_mb,
        "total_bytes": total,
        "project_bytes": project_bytes,
        "user_bytes": user_bytes,
        "team_bytes": own,
        "percent": (int(round(100 * total / limit_bytes)) if limit_bytes else None),
        "projects": projects[:20],
        "accounts": account_rows,
    }


def check_storage_quota(team_id: str, extra_bytes: int = 0) -> None:
    """Stop a new project when the team is over its plan storage limit."""
    plan = plans.limits(team_id)
    limit_mb = plan.get("storage_mb")
    if not limit_mb:
        return
    limit_bytes = int(limit_mb) * 1024 * 1024
    used = team_storage(team_id)["total_bytes"] + max(0, int(extra_bytes))
    if used >= limit_bytes:
        raise HTTPException(
            403,
            f"The {plan['label']} plan allows {limit_mb:,} MB of storage. This team uses "
            f"{used // (1024 * 1024):,} MB. Delete or archive a project, or ask an admin to change the plan.",
        )
