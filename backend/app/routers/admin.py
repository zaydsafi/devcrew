"""Platform console for the SaaS owner: all teams, plans, usage and accounts."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from .. import access, db, plans

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _require_admin(request: Request) -> None:
    if not access.is_admin(getattr(request.state, "user", None)):
        raise HTTPException(403, "Only an admin can open the platform console")


def _count(sql: str, params: tuple[Any, ...] = ()) -> int:
    row = db.query_one(sql, params)
    return int(row["n"]) if row and row["n"] is not None else 0


@router.get("/platform")
def platform(request: Request) -> dict[str, Any]:
    """Totals for the whole platform and one row for each team."""
    _require_admin(request)
    month_start = plans._month_start()
    totals = {
        "users": _count("SELECT COUNT(*) AS n FROM users"),
        "active_users": _count("SELECT COUNT(*) AS n FROM users WHERE COALESCE(disabled, 0) = 0"),
        "teams": _count("SELECT COUNT(*) AS n FROM teams"),
        "projects": _count("SELECT COUNT(*) AS n FROM projects"),
        "runs": _count("SELECT COUNT(*) AS n FROM runs"),
        "runs_this_month": _count("SELECT COUNT(*) AS n FROM runs WHERE created_at >= ?", (month_start,)),
    }
    spend = db.query_one(
        "SELECT COALESCE(SUM(tokens), 0) AS tokens, COALESCE(SUM(cost), 0) AS cost FROM runs"
    ) or {}
    monthly = db.query_one(
        "SELECT COALESCE(SUM(tokens), 0) AS tokens, COALESCE(SUM(cost), 0) AS cost, "
        "COUNT(*) AS runs FROM runs WHERE created_at >= ?",
        (month_start,),
    ) or {}
    totals["tokens"] = int(spend.get("tokens") or 0)
    totals["cost_usd"] = round(float(spend.get("cost") or 0.0), 4)
    totals["tokens_this_month"] = int(monthly.get("tokens") or 0)
    totals["cost_this_month_usd"] = round(float(monthly.get("cost") or 0.0), 4)

    teams = []
    for team in db.query("SELECT * FROM teams ORDER BY created_at, name"):
        teams.append({
            "id": team["id"], "name": team["name"], "created_at": team["created_at"],
            "plan": plans.plan_name(team["id"]), "usage": plans.usage(team["id"]),
        })

    recent_users = [
        {
            "id": row["id"], "username": row["username"], "role": row["role"],
            "team_id": row.get("team_id") or access.DEFAULT_TEAM,
            "disabled": bool(row.get("disabled")), "created_at": row["created_at"],
        }
        for row in db.query("SELECT * FROM users ORDER BY created_at DESC LIMIT 20")
    ]

    return {
        "ok": True,
        "month_start": month_start,
        "settings": {"allow_signup": bool(db.get_settings().get("allow_signup"))},
        "totals": totals,
        "teams": teams,
        "recent_users": recent_users,
        "plans": plans.public_plans(),
    }


@router.get("/overview")
def overview(request: Request) -> dict[str, Any]:
    """Numbers for the SaaS dashboard: growth, recent activity and trouble spots."""
    _require_admin(request)
    base = platform(request)
    week_ago = db.now()[:10]
    try:
        from datetime import datetime, timedelta

        week_ago = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:  # pragma: no cover - clock problems only
        pass
    plans_count: dict[str, int] = {}
    for team in base["teams"]:
        plans_count[team["plan"]] = plans_count.get(team["plan"], 0) + 1
    return {
        **base,
        "plans_count": plans_count,
        "new_users_week": _count("SELECT COUNT(*) AS n FROM users WHERE created_at >= ?", (week_ago,)),
        "new_teams_week": _count("SELECT COUNT(*) AS n FROM teams WHERE created_at >= ?", (week_ago,)),
        "failed_runs": db.query(
            "SELECT id, project_id, request, substr(error, 1, 200) AS error, updated_at FROM runs "
            "WHERE status = 'failed' ORDER BY updated_at DESC LIMIT 8"
        ),
        "recent_audit": db.query("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 15"),
    }


@router.post("/users/{user_id}/password")
def reset_password(user_id: str, request: Request) -> dict[str, Any]:
    """Make a new temporary password for an account and show it once."""
    _require_admin(request)
    row = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if not row:
        raise HTTPException(404, "User not found")
    from .. import security

    import secrets as _secrets

    password = "tmp-" + _secrets.token_urlsafe(9)
    db.update("users", user_id, {"password_hash": security.hash_password(password)})
    db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    actor = getattr(request.state, "user", {}).get("username", "local")
    db.audit(actor, "users.reset_password", row["username"], 200)
    return {"ok": True, "username": row["username"], "password": password}
