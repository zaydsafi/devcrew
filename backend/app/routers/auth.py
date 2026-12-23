"""Local accounts, sign-up, login, plans and user management."""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException, Request, Response

from .. import access, db, google_oauth, plans, schemas, security

router = APIRouter(prefix="/api", tags=["auth"])

# Simple in-memory throttle for login and sign-up: 20 tries for one address in 5 minutes.
_ATTEMPTS: dict[str, list[float]] = {}


def _throttled(key: str, limit: int = 20, window: float = 300.0) -> bool:
    now = time.time()
    recent = [stamp for stamp in _ATTEMPTS.get(key, []) if now - stamp < window]
    if len(recent) >= limit:
        _ATTEMPTS[key] = recent
        return True
    recent.append(now)
    _ATTEMPTS[key] = recent
    return False


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _is_admin(request: Request) -> bool:
    user = getattr(request.state, "user", None)
    return bool(user and user.get("role") == "admin")


def _require_admin(request: Request) -> None:
    if not _is_admin(request):
        raise HTTPException(403, "Only an admin can do this")


def _set_cookie(request: Request, response: Response, token: str) -> None:
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        security.COOKIE_NAME, token, max_age=security.SESSION_DAYS * 86400,
        httponly=True, samesite="lax", secure=secure, path="/",
    )


@router.get("/auth/status")
def auth_status(request: Request) -> dict:
    required = security.auth_required()
    user = getattr(request.state, "user", None)
    return {
        "auth_required": required,
        "has_users": security.has_users(),
        "user": user,
        "login_required": bool(required and not user),
        "google_configured": google_oauth.configured(),
        "signup_enabled": bool(db.get_settings().get("allow_signup")),
    }


@router.post("/auth/signup")
def auth_signup(body: schemas.SetupIn, request: Request, response: Response) -> dict:
    """Create an account and a personal team. Only works when an admin allows sign-ups."""
    if _throttled(f"signup:{_client(request)}"):
        raise HTTPException(429, "Too many attempts. Wait 5 minutes and try again.")
    if not db.get_settings().get("allow_signup"):
        raise HTTPException(403, "New sign-ups are closed. Ask an admin for an account.")
    username = body.username.strip().lower()
    if not username.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise HTTPException(400, "Use letters, numbers, '-', '_' or '.' in the user name")
    if db.query_one("SELECT id FROM users WHERE username = ?", (username,)):
        raise HTTPException(409, "That user name is already used")
    if not security.has_users():
        # The first account on a new server is its admin.
        user = security.create_user(username, body.password, "admin", access.DEFAULT_TEAM)
    else:
        team = {
            "id": f"team-{db.new_id()[:8]}", "name": f"{username}'s team",
            "plan": plans.DEFAULT_PLAN, "created_at": db.now(),
        }
        db.insert("teams", team)
        # A new team tries the Pro plan for a fixed number of days.
        plans.start_trial(team["id"])
        user = security.create_user(username, body.password, "member", team["id"])
    token = security.create_session(user["id"], request.headers.get("user-agent", ""), _client(request))
    _set_cookie(request, response, token)
    db.audit(username, "auth.signup", username, 200)
    return {"ok": True, "user": security.public_user(user), "token": token}


@router.post("/auth/setup")
def auth_setup(body: schemas.SetupIn, request: Request, response: Response) -> dict:
    """Create the first admin account. Only works while there are no users."""
    if security.has_users():
        raise HTTPException(400, "Setup is already done. Log in instead.")
    user = security.create_user(body.username, body.password, "admin", "default")
    token = security.create_session(user["id"], request.headers.get("user-agent", ""), _client(request))
    _set_cookie(request, response, token)
    db.audit(user["username"], "auth.setup", user["username"], 200)
    return {"ok": True, "user": security.public_user(user), "token": token}


@router.post("/auth/login")
def auth_login(body: schemas.LoginIn, request: Request, response: Response) -> dict:
    if _throttled(f"login:{_client(request)}"):
        raise HTTPException(429, "Too many attempts. Wait 5 minutes and try again.")
    username = body.username.strip().lower()
    row = db.query_one("SELECT * FROM users WHERE username = ?", (username,))
    if not row or not security.verify_password(body.password, row["password_hash"]):
        db.audit(username or "unknown", "auth.login", "", 401)
        raise HTTPException(401, "Wrong user name or password")
    if row.get("disabled"):
        db.audit(username, "auth.login", "disabled account", 403)
        raise HTTPException(403, "This account is switched off. Ask an admin to turn it on.")
    token = security.create_session(row["id"], request.headers.get("user-agent", ""), _client(request))
    _set_cookie(request, response, token)
    db.audit(username, "auth.login", username, 200)
    return {"ok": True, "user": security.public_user(row), "token": token}


@router.get("/auth/google/start")
def google_start(request: Request) -> dict:
    if not google_oauth.configured():
        raise HTTPException(503, "Google login is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")
    host = request.headers.get("host", "")
    url = google_oauth.build_auth_url(host)
    return {"url": url}


@router.get("/auth/google/callback")
def google_callback(request: Request, response: Response, code: str = "", state: str = "", error: str = ""):
    if error:
        raise HTTPException(400, f"Google login failed: {error}")
    if not code or not state or not google_oauth.check_state(state):
        raise HTTPException(400, "Invalid or expired login state. Try again.")
    if not google_oauth.configured():
        raise HTTPException(503, "Google login is not configured.")
    host = request.headers.get("host", "")
    try:
        token_data = google_oauth.exchange_code(code, host)
        info = google_oauth.fetch_userinfo(token_data["access_token"])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Google login failed: {exc}")
    email = (info.get("email") or "").strip().lower()
    if not email or not info.get("verified_email", True):
        raise HTTPException(400, "Google account has no verified email")
    # find or create user
    row = db.query_one("SELECT * FROM users WHERE username = ?", (email,))
    if not row:
        is_first = not security.has_users()
        role = "admin" if is_first else "member"
        row = {
            "id": db.new_id(), "username": email, "password_hash": "",
            "role": role, "team_id": "default", "created_at": db.now(),
        }
        db.insert("users", row)
        db.audit("google", "auth.google.create", email, 200)
    token = security.create_session(row["id"], request.headers.get("user-agent", ""), _client(request))
    _set_cookie(request, response, token)
    db.audit(email, "auth.google.login", email, 200)
    # redirect to app root
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url="/", status_code=302)


@router.post("/auth/logout")
def auth_logout(request: Request, response: Response) -> dict:
    token = security.request_token(request)
    user = getattr(request.state, "user", None)
    security.delete_session(token)
    response.delete_cookie(security.COOKIE_NAME, path="/")
    if user and not user.get("local"):
        db.audit(user["username"], "auth.logout", "", 200)
    return {"ok": True}


@router.get("/auth/me")
def auth_me(request: Request) -> dict:
    return {"user": getattr(request.state, "user", None), "auth_required": security.auth_required()}


@router.post("/auth/password")
def change_password(body: schemas.PasswordChange, request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if not user or user.get("local"):
        raise HTTPException(400, "There is no account for the local user. Create accounts in Users and access.")
    row = db.query_one("SELECT * FROM users WHERE id = ?", (user["id"],))
    if not row or not security.verify_password(body.current, row["password_hash"]):
        raise HTTPException(400, "Current password is wrong")
    db.update("users", row["id"], {"password_hash": security.hash_password(body.new)})
    db.audit(user["username"], "auth.password", user["username"], 200)
    return {"ok": True}


@router.get("/teams")
def list_teams(request: Request) -> list[dict]:
    user = getattr(request.state, "user", None)
    rows = []
    for team in db.query("SELECT * FROM teams ORDER BY created_at, name"):
        if not access.is_admin(user) and team["id"] != access.team_of(user):
            continue
        members = db.query_one("SELECT COUNT(*) AS n FROM users WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team["id"],))
        projects = db.query_one("SELECT COUNT(*) AS n FROM projects WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team["id"],))
        rows.append({
            **team, "plan": plans.plan_name(team["id"]),
            "user_count": members["n"] if members else 0, "project_count": projects["n"] if projects else 0,
            "usage": plans.usage(team["id"]),
        })
    return rows


@router.get("/team/plan")
def team_plan(request: Request, team_id: str = "") -> dict:
    """Plan and this month's usage for a team. Admins may ask for any team."""
    user = getattr(request.state, "user", None)
    if team_id and access.is_admin(user):
        target = access.ensure_team(team_id)
    else:
        target = access.team_of(user)
    return plans.summary(target)


@router.put("/teams/{team_id}")
def set_team_plan(team_id: str, body: schemas.TeamPlanIn, request: Request) -> dict:
    """Change the plan of a team. Admins only."""
    _require_admin(request)
    row = db.query_one("SELECT * FROM teams WHERE id = ?", (team_id,))
    if not row:
        raise HTTPException(404, "Team not found")
    plan = body.plan.strip().lower()
    if plan not in plans.PLANS:
        raise HTTPException(400, f"Unknown plan: {plan}")
    # A plan an admin sets by hand replaces any trial.
    db.update("teams", team_id, {"plan": plan, "trial_ends_at": ""})
    actor = getattr(request.state, "user", {}).get("username", "local")
    db.audit(actor, "teams.plan", f"{team_id} -> {plan}", 200)
    return {**row, "plan": plan, "usage": plans.usage(team_id)}


@router.get("/plans")
def list_plans() -> list[dict]:
    return plans.public_plans()


@router.post("/teams")
def create_team(body: schemas.TeamIn, request: Request) -> dict:
    _require_admin(request)
    name = body.name.strip()[:60]
    if not name:
        raise HTTPException(400, "Team name is required")
    # A team made by an admin starts without limits. The admin can pick a plan for it.
    row = {
        "id": f"team-{db.new_id()[:8]}", "name": name,
        "plan": "unlimited", "created_at": db.now(),
    }
    db.insert("teams", row)
    return {**row, "user_count": 0, "project_count": 0, "usage": plans.usage(row["id"])}


@router.delete("/teams/{team_id}")
def delete_team(team_id: str, request: Request) -> dict:
    _require_admin(request)
    row = db.query_one("SELECT * FROM teams WHERE id = ?", (team_id,))
    if not row:
        raise HTTPException(404, "Team not found")
    if team_id == access.DEFAULT_TEAM:
        raise HTTPException(400, "The default team cannot be deleted")
    members = db.query_one("SELECT COUNT(*) AS n FROM users WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team_id,))
    projects = db.query_one("SELECT COUNT(*) AS n FROM projects WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team_id,))
    if (members and members["n"]) or (projects and projects["n"]):
        raise HTTPException(400, "Move its users and projects to another team first")
    db.execute("DELETE FROM teams WHERE id = ?", (team_id,))
    return {"ok": True}


@router.get("/audit")
def audit_log(request: Request, limit: int = 100) -> list[dict]:
    _require_admin(request)
    return db.query("SELECT * FROM audit_log ORDER BY created_at DESC, rowid DESC LIMIT ?", (min(max(1, limit), 500),))


@router.get("/users")
def list_users(request: Request) -> list[dict]:
    _require_admin(request)
    return [security.public_user(row) for row in db.query("SELECT * FROM users ORDER BY created_at")]


@router.post("/users")
def create_user(body: schemas.UserIn, request: Request) -> dict:
    _require_admin(request)
    username = body.username.strip().lower()
    if not username.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise HTTPException(400, "Use letters, numbers, '-', '_' or '.' in the user name")
    if db.query_one("SELECT id FROM users WHERE username = ?", (username,)):
        raise HTTPException(409, "That user name is already used")
    team_id = access.ensure_team(body.team_id) if body.team_id.strip() else access.DEFAULT_TEAM
    plans.check_member_quota(team_id)
    row = security.create_user(username, body.password, body.role, team_id)
    actor = getattr(request.state, "user", {}).get("username", "local")
    db.audit(actor, "users.create", username, 200)
    return security.public_user(row)


@router.put("/users/{user_id}")
def update_user(user_id: str, body: schemas.UserUpdate, request: Request) -> dict:
    _require_admin(request)
    row = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if not row:
        raise HTTPException(404, "User not found")
    values: dict = {}
    if body.role is not None:
        if row["role"] == "admin" and body.role != "admin":
            admins = db.query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin'")
            if admins and admins["n"] <= 1:
                raise HTTPException(400, "Keep at least one admin")
        values["role"] = body.role
        if body.role == "viewer" or body.role == "member":
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    if body.password is not None:
        values["password_hash"] = security.hash_password(body.password)
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    if body.team_id is not None:
        target_team = access.ensure_team(body.team_id)
        if target_team != (row.get("team_id") or access.DEFAULT_TEAM):
            plans.check_member_quota(target_team)
        values["team_id"] = target_team
    if body.disabled is not None:
        current = getattr(request.state, "user", {})
        if body.disabled and current.get("id") == user_id:
            raise HTTPException(400, "You cannot switch off your own account")
        if body.disabled and row["role"] == "admin":
            admins = db.query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND COALESCE(disabled, 0) = 0")
            if admins and admins["n"] <= 1:
                raise HTTPException(400, "Keep at least one active admin")
        values["disabled"] = 1 if body.disabled else 0
        if body.disabled:
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    if values:
        db.update("users", user_id, values)
    actor = getattr(request.state, "user", {}).get("username", "local")
    db.audit(actor, "users.update", row["username"], 200)
    return security.public_user(db.query_one("SELECT * FROM users WHERE id = ?", (user_id,)))


@router.delete("/users/{user_id}")
def delete_user(user_id: str, request: Request) -> dict:
    _require_admin(request)
    row = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if not row:
        raise HTTPException(404, "User not found")
    current = getattr(request.state, "user", {})
    if current.get("id") == user_id:
        raise HTTPException(400, "You cannot delete your own account")
    if row["role"] == "admin":
        admins = db.query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'admin'")
        if admins and admins["n"] <= 1:
            raise HTTPException(400, "Keep at least one admin")
    db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.audit(current.get("username", "local"), "users.delete", row["username"], 200)
    return {"ok": True}


# ------------------------------------------------------------------ sessions
def _current_user(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if not user or user.get("local"):
        raise HTTPException(400, "There is no account for the local user. Make an account first.")
    return user


@router.get("/auth/sessions")
def list_sessions(request: Request) -> list[dict]:
    """The open sessions of the current account. The token itself is never sent."""
    user = _current_user(request)
    current = security.token_id(security.request_token(request))
    rows = db.query("SELECT * FROM sessions WHERE user_id = ? ORDER BY created_at DESC", (user["id"],))
    return [
        {
            "id": row["token_hash"][:16], "created_at": row["created_at"], "expires_at": row["expires_at"],
            "user_agent": row.get("user_agent") or "", "ip": row.get("ip") or "",
            "current": row["token_hash"][:16] == current,
        }
        for row in rows
    ]


@router.post("/auth/sessions/revoke-others")
def revoke_other_sessions(request: Request) -> dict:
    """Sign out every other browser or device of this account."""
    user = _current_user(request)
    removed = security.delete_other_sessions(user["id"], security.request_token(request))
    db.audit(user["username"], "auth.sessions.revoke_others", str(removed), 200)
    return {"ok": True, "removed": removed}


@router.delete("/auth/sessions/{sid}")
def revoke_session(sid: str, request: Request) -> dict:
    user = _current_user(request)
    removed = security.delete_session_by_prefix(user["id"], sid)
    if not removed:
        raise HTTPException(404, "Session not found")
    db.audit(user["username"], "auth.sessions.revoke", sid[:16], 200)
    return {"ok": True, "removed": removed}


# ------------------------------------------------------------------ API keys
@router.get("/keys")
def list_api_keys(request: Request) -> list[dict]:
    """API keys of the current account. An admin sees the keys of all accounts."""
    user = getattr(request.state, "user", None)
    if not user or user.get("local"):
        return []
    if access.is_admin(user):
        rows = db.query(
            "SELECT k.*, u.username FROM api_keys k JOIN users u ON u.id = k.user_id "
            "ORDER BY k.created_at DESC"
        )
    else:
        rows = db.query(
            "SELECT k.*, u.username FROM api_keys k JOIN users u ON u.id = k.user_id "
            "WHERE k.user_id = ? ORDER BY k.created_at DESC",
            (user["id"],),
        )
    return [
        {
            "id": row["id"], "name": row["name"], "prefix": row["prefix"], "team_id": row["team_id"],
            "username": row.get("username") or "", "created_at": row["created_at"],
            "last_used_at": row.get("last_used_at") or "",
        }
        for row in rows
    ]


@router.post("/keys")
def create_api_key(body: schemas.ApiKeyIn, request: Request) -> dict:
    """Make a key for scripts and the command-line tool. The full key is shown once."""
    user = _current_user(request)
    row, token = security.create_api_key(user["id"], access.team_of(user), body.name.strip())
    db.audit(user["username"], "keys.create", row["name"], 200)
    return {
        "id": row["id"], "name": row["name"], "prefix": row["prefix"], "team_id": row["team_id"],
        "created_at": row["created_at"], "last_used_at": "", "token": token,
    }


@router.delete("/keys/{key_id}")
def delete_api_key(key_id: str, request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if not user or user.get("local"):
        raise HTTPException(400, "There is no account for the local user.")
    row = db.query_one("SELECT * FROM api_keys WHERE id = ?", (key_id,))
    if not row:
        raise HTTPException(404, "Key not found")
    if row["user_id"] != user["id"] and not access.is_admin(user):
        raise HTTPException(403, "This key belongs to another account")
    db.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
    db.audit(user["username"], "keys.delete", row["name"], 200)
    return {"ok": True}


# ------------------------------------------------------------------ invites
def _check_team_member(request: Request, team_id: str) -> dict:
    user = getattr(request.state, "user", None)
    if not user or user.get("local"):
        raise HTTPException(400, "There is no account for the local user.")
    if not access.is_admin(user) and access.team_of(user) != team_id:
        raise HTTPException(403, "You can invite people only to your own team")
    return user


@router.get("/teams/{team_id}/invites")
def list_invites(team_id: str, request: Request) -> list[dict]:
    user = _check_team_member(request, access.ensure_team(team_id))
    rows = db.query("SELECT * FROM invites WHERE team_id = ? ORDER BY created_at DESC LIMIT 50", (team_id,))
    return [
        {
            "id": row["id"], "team_id": row["team_id"], "role": row["role"], "prefix": row["prefix"],
            "created_by": row["created_by"], "created_at": row["created_at"], "expires_at": row["expires_at"],
            "used_at": row.get("used_at") or "", "usable": not row.get("used_at") and row["expires_at"] > db.now(),
        }
        for row in rows
        if access.is_admin(user) or row["team_id"] == access.team_of(user)
    ]


@router.post("/teams/{team_id}/invites")
def create_invite(team_id: str, body: schemas.InviteIn, request: Request) -> dict:
    """Make a single-use invite link for a team."""
    team_id = access.ensure_team(team_id)
    user = _check_team_member(request, team_id)
    plans.check_member_quota(team_id)
    row, token = security.create_invite(team_id, body.role, user["username"])
    db.audit(user["username"], "invites.create", f"{team_id} {body.role}", 200)
    return {
        "id": row["id"], "team_id": team_id, "role": row["role"], "token": token,
        "created_at": row["created_at"], "expires_at": row["expires_at"], "usable": True,
    }


@router.delete("/invites/{invite_id}")
def delete_invite(invite_id: str, request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if not user or user.get("local"):
        raise HTTPException(400, "There is no account for the local user.")
    row = db.query_one("SELECT * FROM invites WHERE id = ?", (invite_id,))
    if not row:
        raise HTTPException(404, "Invite not found")
    if not access.is_admin(user) and row["team_id"] != access.team_of(user):
        raise HTTPException(403, "This invite belongs to another team")
    db.execute("DELETE FROM invites WHERE id = ?", (invite_id,))
    db.audit(user["username"], "invites.delete", row["prefix"], 200)
    return {"ok": True}


@router.post("/auth/join")
def auth_join(body: schemas.JoinIn, request: Request, response: Response) -> dict:
    """Join a team with an invite token. Makes the account and logs it in."""
    if _throttled(f"join:{_client(request)}"):
        raise HTTPException(429, "Too many attempts. Wait 5 minutes and try again.")
    invite = security.invite_for_token(body.token.strip())
    if not invite:
        raise HTTPException(400, "This invite is not valid, has been used, or has expired")
    username = body.username.strip().lower()
    if not username.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise HTTPException(400, "Use letters, numbers, '-', '_' or '.' in the user name")
    if db.query_one("SELECT id FROM users WHERE username = ?", (username,)):
        raise HTTPException(409, "That user name is already used")
    plans.check_member_quota(invite["team_id"])
    user = security.create_user(username, body.password, invite["role"], invite["team_id"])
    security.use_invite(invite["id"], username)
    token = security.create_session(user["id"], request.headers.get("user-agent", ""), _client(request))
    _set_cookie(request, response, token)
    db.audit(username, "auth.join", invite["team_id"], 200)
    return {"ok": True, "user": security.public_user(user), "token": token}


# ------------------------------------------------------------------ team export
@router.get("/team/export")
def team_export(request: Request, team_id: str = "") -> dict:
    """A copy of one team's data for a backup or a move. No keys and no passwords."""
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(401, "Login required")
    if team_id and access.is_admin(user):
        target = access.ensure_team(team_id)
    else:
        target = access.team_of(user)
    team = db.query_one("SELECT id, name, plan, created_at FROM teams WHERE id = ?", (target,))
    if not team:
        raise HTTPException(404, "Team not found")
    projects = db.query(
        "SELECT id, name, path, created_at, last_opened_at FROM projects "
        "WHERE COALESCE(NULLIF(team_id, ''), 'default') = ? ORDER BY created_at",
        (target,),
    )
    members = db.query(
        "SELECT id, username, role, disabled, created_at FROM users "
        "WHERE COALESCE(NULLIF(team_id, ''), 'default') = ? ORDER BY created_at",
        (target,),
    )
    runs = db.query_one(
        "SELECT COUNT(*) AS n, COALESCE(SUM(r.tokens), 0) AS t FROM runs r JOIN projects p ON p.id = r.project_id "
        "WHERE COALESCE(NULLIF(p.team_id, ''), 'default') = ?",
        (target,),
    )
    return {
        "exported_at": db.now(),
        "team": team,
        "plan": plans.limits(target),
        "usage": plans.usage(target),
        "members": members,
        "projects": projects,
        "totals": {"members": len(members), "projects": len(projects),
                   "runs": int((runs or {}).get("n") or 0), "tokens": int((runs or {}).get("t") or 0)},
    }
