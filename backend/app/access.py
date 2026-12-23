"""Team access rules: every project belongs to one team.

Admins (and the local user on loopback without logins) see all teams.
Members and viewers see only projects of their own team.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from . import db

DEFAULT_TEAM = "default"


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user and (user.get("local") or user.get("role") == "admin"))


def team_of(user: dict[str, Any] | None) -> str:
    if not user:
        return DEFAULT_TEAM
    return str(user.get("team_id") or DEFAULT_TEAM)


def ensure_team(team_id: str) -> str:
    team_id = (team_id or "").strip() or DEFAULT_TEAM
    if not db.query_one("SELECT id FROM teams WHERE id = ?", (team_id,)):
        raise HTTPException(400, f"Team not found: {team_id}")
    return team_id


def visible_team(user: dict[str, Any] | None) -> str | None:
    """None means all teams are visible."""
    if is_admin(user):
        return None
    return team_of(user)


def project_visible(user: dict[str, Any] | None, project: dict[str, Any] | None) -> bool:
    if not project:
        return False
    team = visible_team(user)
    if team is None:
        return True
    return str(project.get("team_id") or DEFAULT_TEAM) == team


def ensure_project_access(user: dict[str, Any] | None, project_id: str) -> dict[str, Any] | None:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if project and not project_visible(user, project):
        raise HTTPException(403, "This project belongs to another team")
    return project


def ensure_body_project(user: dict[str, Any] | None, project_id: str) -> None:
    ensure_project_access(user, project_id)


def visible_project_ids(user: dict[str, Any] | None) -> set[str] | None:
    if is_admin(user):
        return None
    team = team_of(user)
    return {row["id"] for row in db.query("SELECT id FROM projects WHERE COALESCE(NULLIF(team_id, ''), 'default') = ?", (team,))}
