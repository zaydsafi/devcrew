"""SaaS plans: limits for each team and the checks that enforce them.

A team (a tenant) has one plan. A plan limits projects, members, runs per month
and tokens per month. The admin can change a team's plan at any time.
"""
from __future__ import annotations

import time
from typing import Any

from fastapi import HTTPException

from . import db

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "label": "Free", "price_usd": 0,
        "projects": 2, "members": 1, "runs_per_month": 40, "tokens_per_month": 500_000,
        "automation": False, "autonomous": False,
    },
    "pro": {
        "label": "Pro", "price_usd": 19,
        "projects": 15, "members": 10, "runs_per_month": 500, "tokens_per_month": 5_000_000,
        "automation": True, "autonomous": True,
    },
    "team": {
        "label": "Team", "price_usd": 79,
        "projects": 60, "members": 50, "runs_per_month": 2500, "tokens_per_month": 25_000_000,
        "automation": True, "autonomous": True,
    },
    # The self-hosted default team keeps the old behaviour: no limits.
    "unlimited": {
        "label": "Unlimited", "price_usd": 0,
        "projects": None, "members": None, "runs_per_month": None, "tokens_per_month": None,
        "automation": True, "autonomous": True,
    },
}

DEFAULT_PLAN = "free"


def plan_name(team_id: str) -> str:
    row = db.query_one("SELECT plan FROM teams WHERE id = ?", (team_id,))
    name = (row or {}).get("plan") or DEFAULT_PLAN
    return name if name in PLANS else DEFAULT_PLAN


def limits(team_id: str) -> dict[str, Any]:
    return {"name": plan_name(team_id), **PLANS[plan_name(team_id)]}


def _month_start() -> str:
    return time.strftime("%Y-%m-01T00:00:00Z", time.gmtime())


def usage(team_id: str) -> dict[str, Any]:
    """Counts for one team: projects, members, this month's runs and tokens."""
    def count(sql: str, params: tuple[Any, ...]) -> int:
        row = db.query_one(sql, params)
        return int(row["n"]) if row and row["n"] is not None else 0

    start = _month_start()
    tokens_row = db.query_one(
        "SELECT COALESCE(SUM(r.tokens), 0) AS n, COALESCE(SUM(r.cost), 0) AS c FROM runs r "
        "JOIN projects p ON p.id = r.project_id "
        "WHERE COALESCE(NULLIF(p.team_id, ''), 'default') = ? AND r.created_at >= ?",
        (team_id, start),
    )
    return {
        "projects": count(
            "SELECT COUNT(*) AS n FROM projects WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team_id,)
        ),
        "members": count(
            "SELECT COUNT(*) AS n FROM users WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team_id,)
        ),
        "runs_this_month": count(
            "SELECT COUNT(*) AS n FROM runs r JOIN projects p ON p.id = r.project_id "
            "WHERE COALESCE(NULLIF(p.team_id, ''), 'default') = ? AND r.created_at >= ?",
            (team_id, start),
        ),
        "tokens_this_month": int((tokens_row or {}).get("n") or 0),
        "cost_this_month": float((tokens_row or {}).get("c") or 0.0),
        "month_start": start,
    }


def summary(team_id: str) -> dict[str, Any]:
    team = db.query_one("SELECT id, name FROM teams WHERE id = ?", (team_id,)) or {"id": team_id, "name": team_id}
    return {"team": team, "plan": limits(team_id), "usage": usage(team_id), "plans": public_plans()}


def public_plans() -> list[dict[str, Any]]:
    return [{"name": name, **values} for name, values in PLANS.items()]


def _limit_error(message: str) -> HTTPException:
    return HTTPException(403, message)


def check_project_quota(team_id: str) -> None:
    plan = limits(team_id)
    limit = plan["projects"]
    if limit is not None and usage(team_id)["projects"] >= limit:
        raise _limit_error(
            f"The {plan['label']} plan allows {limit} project(s). Move a project to another team or ask an admin to change the plan."
        )


def check_member_quota(team_id: str) -> None:
    plan = limits(team_id)
    limit = plan["members"]
    if limit is not None and usage(team_id)["members"] >= limit:
        raise _limit_error(
            f"The {plan['label']} plan allows {limit} member(s). Ask an admin to change the plan for this team."
        )


def check_run_quota(team_id: str, mode: str) -> None:
    plan = limits(team_id)
    if mode == "autonomous" and not plan["autonomous"]:
        raise _limit_error(f"Autonomous mode is not in the {plan['label']} plan. Ask an admin to upgrade this team.")
    counts = usage(team_id)
    run_limit = plan["runs_per_month"]
    if run_limit is not None and counts["runs_this_month"] >= run_limit:
        raise _limit_error(
            f"The {plan['label']} plan allows {run_limit} runs each month. Ask an admin to upgrade this team."
        )
    token_limit = plan["tokens_per_month"]
    if token_limit is not None and counts["tokens_this_month"] >= token_limit:
        raise _limit_error(
            f"The {plan['label']} plan allows {token_limit:,} tokens each month. Ask an admin to upgrade this team."
        )


def check_automation(team_id: str) -> None:
    plan = limits(team_id)
    if not plan["automation"]:
        raise _limit_error(f"Automation is not in the {plan['label']} plan. Ask an admin to upgrade this team.")
