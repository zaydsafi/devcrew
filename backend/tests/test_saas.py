"""SaaS tests: sign-up, plans, quotas, disabled accounts and the platform console."""
from __future__ import annotations

from pathlib import Path


def _cleanup_user(client, user_id: str) -> None:
    client.put(f"/api/users/{user_id}", json={"disabled": False})
    client.delete(f"/api/users/{user_id}")


def test_signup_creates_a_personal_team_and_can_be_closed(client) -> None:
    # The very first account on a server is its admin; seed one so sign-up makes a tenant.
    root = client.post("/api/users", json={
        "username": "saas-root", "password": "good-password-1", "role": "admin", "team_id": "default",
    })
    assert root.status_code == 200, root.text
    response = client.post("/api/auth/signup", json={"username": "saas-owner", "password": "good-password-1"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["username"] == "saas-owner"
    assert body["user"]["role"] == "member"
    assert body["user"]["team_id"].startswith("team-")

    # A new team starts a 14-day trial of the Pro plan, then it falls back to Free.
    teams = client.get("/api/teams").json()
    team = next(item for item in teams if item["id"] == body["user"]["team_id"])
    assert team["plan"] == "pro"
    assert team["usage"]["members"] == 1

    # The same name cannot be used twice.
    duplicate = client.post("/api/auth/signup", json={"username": "saas-owner", "password": "good-password-1"})
    assert duplicate.status_code == 409

    # An admin can close sign-ups.
    assert client.put("/api/settings", json={"allow_signup": False}).status_code == 200
    closed = client.post("/api/auth/signup", json={"username": "saas-blocked", "password": "good-password-1"})
    assert closed.status_code == 403
    assert client.get("/api/auth/status").json()["signup_enabled"] is False
    client.put("/api/settings", json={"allow_signup": True})

    _cleanup_user(client, body["user"]["id"])
    assert client.delete(f"/api/teams/{body['user']['team_id']}").status_code == 200
    _cleanup_user(client, root.json()["id"])


def test_free_plan_limits_projects_and_automation(client, tmp_path: Path) -> None:
    team = client.post("/api/teams", json={"name": "saas-free-team"}).json()
    assert team["plan"] == "unlimited"
    assert client.put(f"/api/teams/{team['id']}", json={"plan": "free"}).status_code == 200

    made = []
    for name in ("one", "two"):
        response = client.post("/api/projects/new", json={"name": name, "parent_dir": str(tmp_path), "team_id": team["id"]})
        assert response.status_code == 200, response.text
        made.append(response.json())

    blocked = client.post("/api/projects/new", json={"name": "three", "parent_dir": str(tmp_path), "team_id": team["id"]})
    assert blocked.status_code == 403
    assert "Free plan" in blocked.json()["detail"]

    base = made[0]["id"]
    assert client.post("/api/schedules", json={
        "project_id": base, "request": "Check the build", "interval_minutes": 60, "mode": "act",
    }).status_code == 403

    # Pro raises the limit and turns on automation.
    assert client.put(f"/api/teams/{team['id']}", json={"plan": "pro"}).status_code == 200
    third = client.post("/api/projects/new", json={"name": "three", "parent_dir": str(tmp_path), "team_id": team["id"]})
    assert third.status_code == 200, third.text
    schedule = client.post("/api/schedules", json={
        "project_id": base, "request": "Check the build", "interval_minutes": 60, "mode": "act",
    })
    assert schedule.status_code == 200, schedule.text
    client.delete(f"/api/schedules/{schedule.json()['id']}")

    assert client.put(f"/api/teams/{team['id']}", json={"plan": "not-a-plan"}).status_code == 400

    for row in [*made, third.json()]:
        client.delete(f"/api/projects/{row['id']}")
    assert client.delete(f"/api/teams/{team['id']}").status_code == 200


def test_team_plan_endpoint_reports_usage(client) -> None:
    body = client.get("/api/team/plan").json()
    assert body["plan"]["name"]
    assert {"projects", "members", "runs_this_month", "tokens_this_month"} <= set(body["usage"])
    assert any(item["name"] == "free" for item in body["plans"])


def test_member_quota_and_disabled_accounts(client) -> None:
    team = client.post("/api/teams", json={"name": "saas-member-team"}).json()
    assert client.put(f"/api/teams/{team['id']}", json={"plan": "free"}).status_code == 200
    first = client.post("/api/users", json={
        "username": "saas-member", "password": "good-password-1", "role": "member", "team_id": team["id"],
    })
    assert first.status_code == 200, first.text
    second = client.post("/api/users", json={
        "username": "saas-member-2", "password": "good-password-1", "role": "member", "team_id": team["id"],
    })
    assert second.status_code == 403

    user_id = first.json()["id"]
    assert client.put(f"/api/users/{user_id}", json={"disabled": True}).status_code == 200
    blocked = client.post("/api/auth/login", json={"username": "saas-member", "password": "good-password-1"})
    assert blocked.status_code == 403
    assert client.put("/api/users/{0}".format(user_id), json={"disabled": False}).status_code == 200

    _cleanup_user(client, user_id)
    assert client.delete(f"/api/teams/{team['id']}").status_code == 200


def test_platform_console_shows_totals_and_teams(client) -> None:
    body = client.get("/api/admin/platform")
    assert body.status_code == 200, body.text
    data = body.json()
    assert data["ok"] is True
    assert {"users", "teams", "projects", "runs", "tokens", "cost_usd"} <= set(data["totals"])
    assert any(team["plan"] for team in data["teams"])
    assert any(item["name"] == "unlimited" for item in data["plans"])
    assert data["settings"]["allow_signup"] in (True, False)
