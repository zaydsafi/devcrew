"""Local accounts, password hashing, session tokens and the auth policy.

- Passwords use PBKDF2-HMAC-SHA256 with a per-user salt (standard library only).
- Session tokens are random; the database keeps only their SHA-256 hash.
- Login is required when DEVCREW_AUTH=1 or when the server listens on a
  network address (anything other than 127.0.0.1 / localhost / ::1).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from . import config, db

COOKIE_NAME = "devcrew_session"
SESSION_DAYS = 30
PBKDF2_ROUNDS = 200_000

LOCAL_USER: dict[str, Any] = {
    "id": "local", "username": "local", "role": "admin", "local": True, "created_at": "",
}


def auth_required() -> bool:
    if os.environ.get("DEVCREW_AUTH", "").lower() in ("1", "true", "yes", "on"):
        return True
    return config.host() not in ("127.0.0.1", "localhost", "::1")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, rounds, salt_hex, digest_hex = stored.split("$")
        if scheme != "pbkdf2":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def public_user(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "id": row.get("id", ""), "username": row.get("username", ""),
        "role": row.get("role", "member"), "created_at": row.get("created_at", ""),
        "team_id": row.get("team_id") or "default",
        "disabled": bool(row.get("disabled", False)),
        "local": bool(row.get("local", False)),
    }


def has_users() -> bool:
    row = db.query_one("SELECT COUNT(*) AS n FROM users")
    return bool(row and row["n"])


def create_user(username: str, password: str, role: str = "member", team_id: str = "") -> dict[str, Any]:
    username = username.strip().lower()
    team_id = team_id.strip() or "default"
    row = {
        "id": db.new_id(), "username": username, "password_hash": hash_password(password),
        "role": role if role in ("admin", "member", "viewer") else "member", "team_id": team_id,
        "created_at": db.now(),
    }
    db.insert("users", row)
    return row


def create_session(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    created = _utcnow()
    db.insert("sessions", {
        "token_hash": _token_hash(token), "user_id": user_id,
        "created_at": _stamp(created), "expires_at": _stamp(created + timedelta(days=SESSION_DAYS)),
    })
    return token


def user_for_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    row = db.query_one(
        "SELECT u.*, COALESCE(NULLIF(u.team_id, ''), 'default') AS team_id FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (_token_hash(token), db.now()),
    )
    return public_user(row)


def delete_session(token: str | None) -> None:
    if token:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def user_from_request(request: Any) -> dict[str, Any] | None:
    """Read the session from the cookie or the Authorization: Bearer header."""
    token = request.cookies.get(COOKIE_NAME)
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
    return user_for_token(token)


def request_token(request: Any) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get(COOKIE_NAME)
