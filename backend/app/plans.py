"""SaaS plans: limits for each team, the trial period and the checks that enforce them.

A team (a tenant) has one plan. A plan limits projects, members, runs per month
and tokens per month. The admin can change a team's plan at any time.

A new sign-up team starts a free trial of the Pro plan. When the trial ends, the
team falls back to the Free plan. An admin who sets a plan ends the trial.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from . import db

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "label": "Free", "price_usd": 0,
        "projects": 2, "members": 1, "runs_per_month": 40, "tokens_per_month": 500_000,
        "storage_mb": 200, "automation": False, "autonomous": False,
    },
    "pro": {
        "label": "Pro", "price_usd": 19,
        "projects": 15, "members": 10, "runs_per_month": 500, "tokens_per_month": 5_000_000,
        "storage_mb": 2_048, "automation": True, "autonomous": True,
    },
    "team": {
        "label": "Team", "price_usd": 79,
        "projects": 60, "members": 50, "runs_per_month": 2500, "tokens_per_month": 25_000_000,
        "storage_mb": 10_240, "automation": True, "autonomous": True,
    },
    # The self-hosted default team keeps the old behaviour: no limits.
    "unlimited": {
        "label": "Unlimited", "price_usd": 0,
        "projects": None, "members": None, "runs_per_month": None, "tokens_per_month": None,
        "storage_mb": None, "automation": True, "autonomous": True,
    },
}

DEFAULT_PLAN = "free"
TRIAL_PLAN = "pro"
TRIAL_DAYS = 14
WARN_AT_PERCENT = 80


def _stamp(offset_seconds: float = 0.0) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + offset_seconds))


def _team(team_id: str) -> dict[str, Any]:
    return db.query_one("SELECT * FROM teams WHERE id = ?", (team_id,)) or {}


def start_trial(team_id: str) -> str:
    """Put a team on the Pro plan for TRIAL_DAYS days. Returns the end time."""
    ends = _stamp(TRIAL_DAYS * 86400)
    db.update("teams", team_id, {"plan": TRIAL_PLAN, "trial_ends_at": ends})
    return ends


def end_trial(team_id: str) -> None:
    db.update("teams", team_id, {"trial_ends_at": ""})


def trial_ends_at(team_id: str) -> str:
    return str(_team(team_id).get("trial_ends_at") or "")


def trial_days_left(team_id: str) -> int:
    ends = trial_ends_at(team_id)
    if not ends:
        return 0
    try:
        end = datetime.strptime(ends, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return 0
    seconds = (end - datetime.now(timezone.utc)).total_seconds()
    return max(0, int(seconds // 86400))


def _expire_trial_if_due(team_id: str) -> None:
    row = _team(team_id)
    ends = str(row.get("trial_ends_at") or "")
    if ends and ends <= _stamp():
        db.update("teams", team_id, {"plan": DEFAULT_PLAN, "trial_ends_at": ""})


def plan_name(team_id: str) -> str:
    row = _team(team_id)
    if not row:
        return DEFAULT_PLAN
    _expire_trial_if_due(team_id)
    row = _team(team_id)
    name = row.get("plan") or DEFAULT_PLAN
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


def percent_of_limit(used: int, limit: int | None) -> int | None:
    """Whole percent of a limit that is used. None when the plan has no limit."""
    if not limit or limit <= 0:
        return None
    return int(round(100 * used / limit))


def warnings(team_id: str) -> list[dict[str, Any]]:
    """Teams near a monthly limit get one warning for each limit at or above 80%."""
    plan = limits(team_id)
    counts = usage(team_id)
    rows: list[dict[str, Any]] = []
    for key, limit_key, label in (
        ("runs_this_month", "runs_per_month", "runs"),
        ("tokens_this_month", "tokens_per_month", "tokens"),
    ):
        pct = percent_of_limit(counts[key], plan[limit_key])
        if pct is not None and pct >= WARN_AT_PERCENT:
            rows.append({
                "kind": label,
                "percent": pct,
                "message": f"{pct}% of the monthly {label} limit is used on the {plan['label']} plan.",
            })
    return rows


def summary(team_id: str) -> dict[str, Any]:
    team = db.query_one("SELECT id, name FROM teams WHERE id = ?", (team_id,)) or {"id": team_id, "name": team_id}
    return {
        "team": team, "plan": limits(team_id), "usage": usage(team_id), "plans": public_plans(),
        "trial_ends_at": trial_ends_at(team_id), "trial_days_left": trial_days_left(team_id),
        "warnings": warnings(team_id),
    }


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
