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
