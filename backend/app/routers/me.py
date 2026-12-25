"""Private account space: own model keys, preferences, storage and devices.

These routes work for every signed-in account. They never touch the owner
settings. A key saved here belongs to the account that saved it and is used
only for that account's model calls.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Header, HTTPException, Request

from .. import access, devices, secrets as secret_store, security, userdata
from ..config import data_dir
from ..providers import llm, registry

router = APIRouter(prefix="/api", tags=["me"])


def _user(request: Request) -> dict[str, Any]:
    user = getattr(request.state, "user", None) or security.LOCAL_USER
    return user


def _user_id(request: Request) -> str:
    return str(_user(request).get("id") or "local")


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    user = _user(request)
    team_id = access.team_of(user)
    folder = userdata.user_dir(_user_id(request))
    try:
        folder_text = str(folder.relative_to(data_dir()))
    except ValueError:
        folder_text = str(folder)
    return {
        "id": user.get("id"), "username": user.get("username"), "role": user.get("role"),
        "team_id": team_id, "is_admin": access.is_admin(user),
        "private_folder": folder_text, "preferences": userdata.preferences(_user_id(request)),
    }


@router.get("/me/providers")
def my_providers(request: Request) -> dict[str, Any]:
    uid = _user_id(request)
    return {
        "providers": userdata.provider_rows(uid),
        "preferences": userdata.preferences(uid),
        "folder": str(userdata.user_dir(uid).relative_to(data_dir())),
    }


@router.put("/me/providers/{name}/key")
def save_my_key(name: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    if name not in registry.PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    key = str(body.get("key") or "").strip()
    if not key:
        raise HTTPException(400, "Key is empty")
    base_url = str(body.get("base_url") or "").strip().rstrip("/")
    if name == "custom" and base_url and not base_url.startswith(("http://", "https://")):
        raise HTTPException(400, "Custom provider needs an http(s) base URL")
    userdata.set_provider_key(_user_id(request), name, key, base_url)
    return {"ok": True, "key_hint": secret_store.mask(key)}


@router.delete("/me/providers/{name}/key")
def delete_my_key(name: str, request: Request) -> dict[str, Any]:
    if name not in registry.PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    userdata.delete_provider_key(_user_id(request), name)
    return {"ok": True}


@router.post("/me/providers/{name}/test")
async def test_my_key(name: str, request: Request, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    if name not in registry.PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    uid = _user_id(request)
    key = userdata.provider_key(uid, name)
    if not key:
        raise HTTPException(400, "Save your own key for this provider first")
    base = str(body.get("base_url") or "") or userdata.provider_base(uid, name) or None
    try:
        return await llm.test_connection(name, str(body.get("model") or ""), base, api_key=key)
    except llm.ProviderError as exc:
        raise HTTPException(400, str(exc)) from None


@router.get("/me/providers/{name}/models")
async def my_models(name: str, request: Request) -> dict[str, Any]:
    if name not in registry.PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    uid = _user_id(request)
    key = userdata.provider_key(uid, name) or None
    base = userdata.provider_base(uid, name) or None
    try:
        return {"models": await llm.list_models(name, base, api_key=key)}
    except llm.ProviderError as exc:
        raise HTTPException(400, str(exc)) from None


@router.put("/me/preferences")
def save_preferences(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    provider = str(body.get("provider") or "").strip()
    if provider and provider not in registry.PROVIDERS:
        raise HTTPException(400, "Unknown provider")
    return userdata.set_preferences(_user_id(request), provider, str(body.get("model") or ""))


# ------------------------------------------------------------------ storage
@router.get("/me/storage")
def my_storage(request: Request) -> dict[str, Any]:
    user = _user(request)
    team_id = access.team_of(user)
    uid = _user_id(request)
    own = userdata.folder_bytes(userdata.user_dir(uid))
    return {"private_folder_bytes": own, **userdata.team_storage(team_id)}


@router.post("/me/storage/cleanup")
def cleanup_storage(request: Request) -> dict[str, Any]:
    """Remove temporary files from the account's private folder."""
    import shutil

    folder = userdata.user_dir(_user_id(request))
    freed = 0
    for name in ("tmp", "cache"):
        target = folder / name
        if target.is_dir():
            freed += userdata.folder_bytes(target)
            shutil.rmtree(target, ignore_errors=True)
    return {"ok": True, "freed_bytes": freed}


# ------------------------------------------------------------------ devices
@router.get("/me/devices")
def my_devices(request: Request) -> list[dict[str, Any]]:
    return devices.list_devices(_user_id(request))


@router.post("/me/devices")
def add_device(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "Give the device a name")
    kind = str(body.get("kind") or "phone")
    row, token = devices.create_device(_user_id(request), name, kind)
    # The token is shown once. The database keeps only its hash.
    return {**row, "token": token}


@router.put("/me/devices/{device_id}")
def change_device(device_id: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return devices.update_device(_user_id(request), device_id, body)


@router.delete("/me/devices/{device_id}")
def remove_device(device_id: str, request: Request) -> dict[str, Any]:
    devices.delete_device(_user_id(request), device_id)
    return {"ok": True}


@router.post("/me/devices/{device_id}/command")
def send_device_command(device_id: str, request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Queue an action for a device. An agent calls this same route."""
    return devices.queue_command(
        _user_id(request), device_id, str(body.get("action") or ""),
        body.get("args") if isinstance(body.get("args"), dict) else {},
    )


@router.get("/me/devices/{device_id}/commands")
def device_commands(device_id: str, request: Request) -> list[dict[str, Any]]:
    from .. import db
    import json as _json

    devices.get_device(_user_id(request), device_id)
    rows = db.query("SELECT * FROM device_commands WHERE device_id = ? ORDER BY created_at DESC LIMIT 30", (device_id,))
    for row in rows:
        try:
            row["args"] = _json.loads(row.get("args") or "{}")
        except Exception:
            row["args"] = {}
    return rows


# ------------------------------------------------------------------ device side
@router.post("/devices/poll")
def device_poll(authorization: str = Header(default="")) -> dict[str, Any]:
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else authorization.strip()
    return devices.poll(token)


@router.post("/devices/result")
def device_result(body: dict[str, Any] = Body(...), authorization: str = Header(default="")) -> dict[str, Any]:
    token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else authorization.strip()
    return devices.finish(token, str(body.get("command_id") or ""), str(body.get("result") or ""))
