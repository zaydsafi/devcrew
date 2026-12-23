"""Google OAuth (Sign in with Google) helpers. Standard library only."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
import urllib.request
from typing import Any

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

# In-memory, short-lived state store (single process).
_states: dict[str, float] = {}
_STATE_TTL = 600


def client_id() -> str:
    return os.environ.get("GOOGLE_CLIENT_ID", "").strip()


def client_secret() -> str:
    return os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()


def configured() -> bool:
    return bool(client_id() and client_secret())


def _redirect_uri(request_host: str = "") -> str:
    explicit = os.environ.get("GOOGLE_REDIRECT_URI", "").strip()
    if explicit:
        return explicit
    host = request_host or "127.0.0.1:8000"
    scheme = "https" if os.environ.get("DEVCREW_HTTPS") else "http"
    return f"{scheme}://{host}/api/auth/google/callback"


def new_state() -> str:
    state = secrets.token_urlsafe(24)
    _states[state] = time.time()
    # prune
    cutoff = time.time() - _STATE_TTL
    for key in [k for k, v in _states.items() if v < cutoff]:
        del _states[key]
    return state


def check_state(state: str) -> bool:
    ts = _states.pop(state, None)
    if ts is None:
        return False
    return (time.time() - ts) <= _STATE_TTL


def build_auth_url(redirect_host: str = "") -> str:
    state = new_state()
    params = {
        "client_id": client_id(),
        "redirect_uri": _redirect_uri(redirect_host),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return GOOGLE_AUTH_URL + "?" + urllib.parse.urlencode(params)


def exchange_code(code: str, redirect_host: str = "") -> dict[str, Any]:
    data = urllib.parse.urlencode({
        "code": code,
        "client_id": client_id(),
        "client_secret": client_secret(),
        "redirect_uri": _redirect_uri(redirect_host),
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(GOOGLE_TOKEN_URL, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_userinfo(access_token: str) -> dict[str, Any]:
    req = urllib.request.Request(GOOGLE_USERINFO_URL)
    req.add_header("Authorization", f"Bearer {access_token}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))
