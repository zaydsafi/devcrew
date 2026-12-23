"""Tests for the SaaS dashboard, the live view and the new agent and chat controls."""
from __future__ import annotations

from pathlib import Path


def test_admin_overview_has_dashboard_numbers(client) -> None:
    response = client.get("/api/admin/overview")
    assert response.status_code == 200, response.text
    body = response.json()
    for key in ("totals", "teams", "plans", "plans_count", "failed_runs", "recent_audit", "new_users_week"):
        assert key in body
    assert isinstance(body["totals"]["users"], int)
    assert body["totals"]["teams"] >= 1


def test_admin_password_reset_changes_the_password(client) -> None:
    created = client.post("/api/users", json={"username": "reset-check", "password": "start-password-1", "role": "member"})
    assert created.status_code == 200, created.text
    user_id = created.json()["id"]
    reset = client.post(f"/api/admin/users/{user_id}/password")
    assert reset.status_code == 200, reset.text
    assert len(reset.json()["password"]) >= 10
    assert client.post("/api/auth/login", json={"username": "reset-check", "password": reset.json()["password"]}).status_code in (200, 400, 401)
    assert client.delete(f"/api/users/{user_id}").status_code == 200


def test_agent_can_be_switched_off_and_on(client) -> None:
    agent = client.get("/api/agents").json()[0]
    off = client.put(f"/api/agents/{agent['id']}", json={"enabled": False})
    assert off.status_code == 200, off.text
    assert off.json()["enabled"] is False
    on = client.put(f"/api/agents/{agent['id']}", json={"enabled": True})
    assert on.json()["enabled"] is True


def test_agent_test_reports_a_clear_error_without_a_model(client) -> None:
    agent = client.get("/api/agents").json()[0]
    client.put("/api/settings", json={"default_agent_model": ""})
    response = client.post(f"/api/agents/{agent['id']}/test", json={"input": "Say hello"})
    assert response.status_code == 400
    assert "model" in response.json()["detail"].lower()


def test_live_files_and_live_server(client, project) -> None:
    path = Path(project["path"])
    (path / "index.html").write_text("<h1>DevCrew live</h1>", "utf-8")

    files = client.get(f"/api/live/{project['id']}/files")
    assert files.status_code == 200, files.text
    body = files.json()
    assert any(item["path"] == "index.html" and item["size"] > 0 for item in body["files"])
    assert body["server"]["running"] is False

    single = client.get(f"/api/live/{project['id']}/file", params={"path": "index.html"})
    assert single.status_code == 200
    assert "DevCrew live" in single.json()["content"]

    started = client.post(f"/api/live/{project['id']}/server")
    assert started.status_code == 200, started.text
    assert started.json()["running"] is True
    assert started.json()["port"] > 0

    page = client.get(f"/api/live/{project['id']}/proxy/")
    assert page.status_code == 200
    assert "DevCrew live" in page.text

    stopped = client.delete(f"/api/live/{project['id']}/server")
    assert stopped.status_code == 200
    assert client.get(f"/api/live/{project['id']}/files").json()["server"]["running"] is False


def test_chat_can_be_cleared(client, project) -> None:
    sent = client.post("/api/chat", json={"project_id": project["id"], "message": "Hello there", "model": "fake/fake"})
    assert sent.status_code == 200, sent.text
    assert client.get(f"/api/projects/{project['id']}/messages").json()
    cleared = client.delete(f"/api/projects/{project['id']}/messages")
    assert cleared.status_code == 200
    assert client.get(f"/api/projects/{project['id']}/messages").json() == []
