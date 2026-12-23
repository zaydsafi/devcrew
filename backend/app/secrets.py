"""API keys live in the OS keychain. A 0600 file is the fallback when no keychain exists."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import data_dir

SERVICE = "devcrew"

try:  # keyring is optional at test time
    import keyring  # type: ignore

    _HAS_KEYRING = True
except Exception:  # pragma: no cover - depends on the platform
    keyring = None  # type: ignore
    _HAS_KEYRING = False


def _fallback_path() -> Path:
    return data_dir() / "secrets.json"


def _read_fallback() -> dict[str, str]:
    path = _fallback_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text("utf-8"))
    except Exception:
        return {}


def _write_fallback(values: dict[str, str]) -> None:
    path = _fallback_path()
    path.write_text(json.dumps(values), "utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def storage_kind() -> str:
    if not _HAS_KEYRING:
        return "file"
    try:
        keyring.get_password(SERVICE, "probe")  # may raise when no backend is usable
        return "keychain"
    except Exception:
        return "file"


def set_key(provider: str, key: str) -> None:
    key = key.strip()
    if _HAS_KEYRING:
        try:
            keyring.set_password(SERVICE, provider, key)
            return
        except Exception:
            pass
    values = _read_fallback()
    values[provider] = key
    _write_fallback(values)


def get_key(provider: str) -> str | None:
    if _HAS_KEYRING:
        try:
            value = keyring.get_password(SERVICE, provider)
            if value:
                return value
        except Exception:
            pass
    return _read_fallback().get(provider)


def delete_key(provider: str) -> None:
    if _HAS_KEYRING:
        try:
            keyring.delete_password(SERVICE, provider)
        except Exception:
            pass
    values = _read_fallback()
    if provider in values:
        del values[provider]
        _write_fallback(values)


def mask(key: str | None) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "•" * len(key)
    return f"{key[:4]}…{key[-4:]}"
