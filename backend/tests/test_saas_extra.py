"""Advanced SaaS tests: trial period, API keys, sessions, invites, warnings, export.

These tests start a real server with logins on, so the cookie and Bearer paths
are the same as in production.
"""
from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

from .conftest import BACKEND

ROOT_USER = "saas-root"
ROOT_PASS = "root-password-1"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def live():
    home = tempfile.mkdtemp(prefix="devcrew-saas-extra-")
    port = _free_port()
    env = os.environ.copy()
    env.update({
        "DEVCREW_HOME": home, "DEVCREW_FAKE": "1", "DEVCREW_NO_DOCKER": "1",
        "DEVCREW_AUTH": "1", "DEVCREW_SCHEDULER_SECONDS": "3600",
    })
    log = open(Path(home) / "server.log", "wb")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(BACKEND), env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 25
    while time.time() < deadline:
        try:
            if httpx.get(f"{base}/api/health", timeout=1).status_code == 200:
                break
        except Exception:
            time.sleep(0.2)
    else:
        process.terminate()
        raise RuntimeError("Test server did not start: " + (Path(home) / "server.log").read_text("utf-8", errors="ignore")[-2000:])
    yield base, Path(home) / "devcrew.sqlite3"
    process.terminate()
    try:
        process.wait(5)
    except subprocess.TimeoutExpired:
        process.kill()
    log.close()


def _client(base: str) -> httpx.Client:
    return httpx.Client(base_url=base, timeout=30)


def test_setup_and_trial_plan(live) -> None:
    base, db_file = live
    with _client(base) as root:
        response = root.post("/api/auth/setup", json={"username": ROOT_USER, "password": ROOT_PASS})
        assert response.status_code == 200, response.text

    with _client(base) as owner:
        signup = owner.post("/api/auth/signup", json={"username": "trial-owner", "password": "owner-password-1"})
        assert signup.status_code == 200, signup.text
        team_id = signup.json()["user"]["team_id"]

        plan = owner.get("/api/team/plan").json()
        assert plan["plan"]["name"] == "pro", "a new sign-up team starts a Pro trial"
        assert 13 <= plan["trial_days_left"] <= 14
        assert plan["trial_ends_at"]
        assert plan["warnings"] == []

        # When the trial is over the team falls back to Free.
        with sqlite3.connect(db_file) as conn:
            conn.execute("UPDATE teams SET trial_ends_at = ? WHERE id = ?", ("2000-01-01T00:00:00Z", team_id))
            conn.commit()
        after = owner.get("/api/team/plan").json()
        assert after["plan"]["name"] == "free"
        assert after["trial_days_left"] == 0

        assert owner.put("/api/teams/" + team_id, json={"plan": "pro"}).status_code == 403  # members cannot set plans


def test_api_keys_authenticate_and_revoke(live) -> None:
    base, _ = live
    with _client(base) as root:
        assert root.post("/api/auth/login", json={"username": ROOT_USER, "password": ROOT_PASS}).status_code == 200
        created = root.post("/api/keys", json={"name": "ci-runner"})
        assert created.status_code == 200, created.text
        body = created.json()
        assert body["token"].startswith("dc_")
        assert body["token"].startswith(body["prefix"])
        key_id = body["id"]

        with _client(base) as script:
            headers = {"Authorization": f"Bearer {body['token']}"}
            me = script.get("/api/auth/me", headers=headers)
            assert me.status_code == 200, me.text
            assert me.json()["user"]["username"] == ROOT_USER
            listed = script.get("/api/keys", headers=headers).json()
            mine = next(row for row in listed if row["id"] == key_id)
            assert mine["last_used_at"], "the key records when it was used"
            assert "token" not in mine and "key_hash" not in mine

        assert root.delete(f"/api/keys/{key_id}").status_code == 200
        with _client(base) as script:
            assert script.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"}).status_code == 401


def test_sessions_list_and_revoke_others(live) -> None:
    base, _ = live
    with _client(base) as first:
        assert first.post("/api/auth/login", json={"username": ROOT_USER, "password": ROOT_PASS}).status_code == 200
        with _client(base) as second:
            assert second.post("/api/auth/login", json={"username": ROOT_USER, "password": ROOT_PASS}).status_code == 200
            rows = second.get("/api/auth/sessions").json()
            assert len(rows) >= 2
            assert sum(1 for row in rows if row["current"]) == 1
            assert all(len(row["id"]) == 16 for row in rows)

            removed = second.post("/api/auth/sessions/revoke-others")
            assert removed.status_code == 200
            assert removed.json()["removed"] >= 1

            assert first.get("/api/auth/me").status_code == 401
            assert second.get("/api/auth/me").status_code == 200


def test_invites_join_once_and_export(live) -> None:
    base, _ = live
    with _client(base) as root:
        assert root.post("/api/auth/login", json={"username": ROOT_USER, "password": ROOT_PASS}).status_code == 200
        invite = root.post("/api/teams/default/invites", json={"role": "member"})
        assert invite.status_code == 200, invite.text
        token = invite.json()["token"]

        with _client(base) as guest:
            joined = guest.post("/api/auth/join", json={
                "token": token, "username": "invited-one", "password": "invited-password-1",
            })
            assert joined.status_code == 200, joined.text
            assert joined.json()["user"]["role"] == "member"
            assert joined.json()["user"]["team_id"] == "default"
            # The same invite cannot be used again.
            again = guest.post("/api/auth/join", json={
                "token": token, "username": "invited-two", "password": "invited-password-1",
            })
            assert again.status_code == 400

            me = guest.get("/api/auth/me").json()["user"]
            export = guest.get("/api/team/export")
            assert export.status_code == 200, export.text
            data = export.json()
            assert {"team", "plan", "usage", "members", "projects", "totals"} <= set(data)
            assert any(row["username"] == me["username"] for row in data["members"])
            assert "password_hash" not in json.dumps(data)

        listed = root.get("/api/teams/default/invites").json()
        used = next(row for row in listed if row["prefix"] == token[:8])
        assert used["used_at"] and used["usable"] is False
        assert root.delete(f"/api/invites/{used['id']}").status_code == 200

        taken = root.post("/api/auth/join", json={
            "token": "not-a-real-invite-token", "username": "invited-three", "password": "invited-password-1",
        })
        assert taken.status_code == 400

        # Remove the invited account again so the default team stays small.
        users = root.get("/api/users").json()
        invited = next(row for row in users if row["username"] == "invited-one")
        assert root.delete(f"/api/users/{invited['id']}").status_code == 200


def test_member_quota_blocks_invites_on_a_full_team(live) -> None:
    base, _ = live
    with _client(base) as root:
        assert root.post("/api/auth/login", json={"username": ROOT_USER, "password": ROOT_PASS}).status_code == 200
        team = root.post("/api/teams", json={"name": "extra-small"}).json()
        assert root.put(f"/api/teams/{team['id']}", json={"plan": "free"}).status_code == 200
        member = root.post("/api/users", json={
            "username": "extra-member", "password": "member-password-1", "role": "member", "team_id": team["id"],
        })
        assert member.status_code == 200, member.text
        blocked = root.post(f"/api/teams/{team['id']}/invites", json={"role": "member"})
        assert blocked.status_code == 403
        assert "Free plan" in blocked.json()["detail"]

        assert root.delete(f"/api/users/{member.json()['id']}").status_code == 200
        assert root.delete(f"/api/teams/{team['id']}").status_code == 200


def test_non_admin_cannot_set_plans_or_export_other_teams(live) -> None:
    base, _ = live
    with _client(base) as root:
        assert root.post("/api/auth/login", json={"username": ROOT_USER, "password": ROOT_PASS}).status_code == 200
        other = root.post("/api/teams", json={"name": "other-team"}).json()
        assert root.put(f"/api/teams/{other['id']}", json={"plan": "pro"}).status_code == 200
        user = root.post("/api/users", json={
            "username": "extra-outside", "password": "outside-password-1", "role": "member", "team_id": other["id"],
        }).json()
        with _client(base) as outside:
            assert outside.post("/api/auth/login", json={"username": "extra-outside", "password": "outside-password-1"}).status_code == 200
            assert outside.get(f"/api/team/export?team_id={other['id']}").json()["team"]["id"] == other["id"]
            assert outside.get("/api/team/export?team_id=default").json()["team"]["id"] == other["id"]
            admin_only = outside.get("/api/admin/platform")
            assert admin_only.status_code == 403
        assert root.delete(f"/api/users/{user['id']}").status_code == 200
        assert root.delete(f"/api/teams/{other['id']}").status_code == 200


def test_usage_warning_threshold() -> None:
    from app import db, plans

    db.init_db()  # the in-process data folder has no tables until the first start

    assert plans.percent_of_limit(80, 100) == 80
    assert plans.percent_of_limit(79, 100) == 79
    assert plans.percent_of_limit(5, None) is None
    assert plans.warnings("default") == []
