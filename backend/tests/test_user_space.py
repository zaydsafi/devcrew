"""Tests for the private account space, storage, live preview and advanced schedules."""
from __future__ import annotations

from pathlib import Path


def test_my_key_is_stored_apart_and_never_shown(client) -> None:
    saved = client.put("/api/me/providers/openai/key", json={"key": "sk-test-1234567890", "base_url": ""})
    assert saved.status_code == 200, saved.text
    assert "1234567890" not in saved.text

    listing = client.get("/api/me/providers")
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["folder"].startswith("users/")
    row = next(item for item in body["providers"] if item["name"] == "openai")
    assert row["has_key"] is True
    assert "sk-test-1234567890" not in listing.text
    assert row["key_hint"].startswith("sk-t")

    # The owner provider list must not change.
    owner = client.get("/api/providers").json()["providers"]
    assert next(item for item in owner if item["name"] == "openai")["has_key"] is False

    assert client.delete("/api/me/providers/openai/key").status_code == 200
    after = client.get("/api/me/providers").json()["providers"]
    assert next(item for item in after if item["name"] == "openai")["has_key"] is False


def test_my_preferences_round_trip(client) -> None:
    response = client.put("/api/me/preferences", json={"provider": "ollama", "model": "ollama/llama3.1"})
    assert response.status_code == 200, response.text
    assert response.json()["provider"] == "ollama"
    assert client.get("/api/me").json()["preferences"]["model"] == "ollama/llama3.1"
    assert client.put("/api/me/preferences", json={"provider": "nope"}).status_code == 400
    client.put("/api/me/preferences", json={"provider": "", "model": ""})


def test_storage_report_follows_the_plan(client) -> None:
    body = client.get("/api/me/storage").json()
    for key in ("total_bytes", "project_bytes", "user_bytes", "percent", "plan", "projects"):
        assert key in body
    assert body["total_bytes"] >= body["project_bytes"]
    # The default team is on the unlimited plan.
    assert body["limit_mb"] is None
    plans = client.get("/api/plans").json()
    free = next(item for item in plans if item["name"] == "free")
    assert free["storage_mb"] == 200


def test_device_permission_gates_every_command(client) -> None:
    created = client.post("/api/me/devices", json={"name": "Test phone", "kind": "phone"})
    assert created.status_code == 200, created.text
    device = created.json()
    token = device["token"]
    assert token.startswith("dv_")

    refused = client.post(f"/api/me/devices/{device['id']}/command", json={"action": "show_message"})
    assert refused.status_code == 403

    allowed = client.put(f"/api/me/devices/{device['id']}", json={"allowed": True})
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["allowed"] is True

    queued = client.post(f"/api/me/devices/{device['id']}/command", json={"action": "show_message", "args": {"text": "hi"}})
    assert queued.status_code == 200, queued.text
    assert client.post(f"/api/me/devices/{device['id']}/command", json={"action": "rm -rf /"}).status_code == 400

    # The device side uses its own token and needs no login.
    polled = client.post("/api/devices/poll", headers={"Authorization": f"Bearer {token}"})
    assert polled.status_code == 200, polled.text
    commands = polled.json()["commands"]
    assert len(commands) == 1 and commands[0]["action"] == "show_message"
    assert client.post("/api/devices/poll", headers={"Authorization": "Bearer dv_wrong"}).status_code == 401

    done = client.post("/api/devices/result", headers={"Authorization": f"Bearer {token}"}, json={"command_id": commands[0]["id"], "result": "shown"})
    assert done.status_code == 200

    assert client.delete(f"/api/me/devices/{device['id']}").status_code == 200
    assert client.get("/api/me/devices").json() == []


def test_live_settings_and_static_preview(client, project) -> None:
    folder = Path(project["path"])
    (folder / "index.html").write_text("<h1>Static preview</h1>", "utf-8")

    saved = client.put(f"/api/live/{project['id']}/settings", json={"dev_command": "python3 -m http.server {port}", "live_port": 4321})
    assert saved.status_code == 200, saved.text
    assert saved.json()["live_port"] == 4321
    assert client.put(f"/api/live/{project['id']}/settings", json={"live_port": 80}).status_code == 400

    files = client.get(f"/api/live/{project['id']}/files").json()
    assert files["static_index"] is True
    assert files["dev_command"] == "python3 -m http.server {port}"
    assert files["live_port"] == 4321

    page = client.get(f"/api/live/{project['id']}/static/")
    assert page.status_code == 200
    assert "Static preview" in page.text
    assert client.get(f"/api/live/{project['id']}/static/../outside.txt").status_code in (400, 404)
    client.put(f"/api/live/{project['id']}/settings", json={"dev_command": "", "live_port": 0})


def test_schedule_daily_time_and_retries(client, project) -> None:
    created = client.post("/api/schedules", json={
        "project_id": project["id"], "request": "Run the checks", "interval_minutes": 120,
        "at_time": "09:30", "max_retries": 2, "then_request": "Write a short report",
    })
    assert created.status_code == 200, created.text
    row = created.json()
    assert row["at_time"] == "09:30"
    assert row["max_retries"] == 2
    assert row["then_request"] == "Write a short report"
    assert row["next_run"].endswith("09:30:00Z")

    bad = client.post("/api/schedules", json={"project_id": project["id"], "request": "x", "interval_minutes": 10, "at_time": "25:00"})
    assert bad.status_code == 400

    updated = client.put(f"/api/schedules/{row['id']}", json={"at_time": "18:05", "max_retries": 1})
    assert updated.status_code == 200, updated.text
    assert updated.json()["at_time"] == "18:05"
    assert updated.json()["retry_count"] == 0
    assert updated.json()["next_run"].endswith("18:05:00Z")

    assert client.delete(f"/api/schedules/{row['id']}").status_code == 200


def test_local_ai_status_and_offline_switch(client) -> None:
    """Every account can pick a local model and turn on offline mode."""
    info = client.get("/api/me/local")
    assert info.status_code == 200, info.text
    body = info.json()
    assert {"running", "models", "offline", "base_url", "default_model"} <= set(body)
    assert body["offline"] is False

    saved = client.put("/api/me/local", json={"offline": True, "model": "ollama/llama3.2"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["offline"] is True
    assert saved.json()["model"] == "ollama/llama3.2"
    after = client.get("/api/me/local").json()
    assert after["offline"] is True and after["preferred_model"] == "ollama/llama3.2"

    # A cloud address is refused: the local server must be on this machine.
    bad = client.put("/api/me/local", json={"base_url": "https://example.com/v1"})
    assert bad.status_code == 400 and "this machine" in bad.json()["detail"]

    good = client.put("/api/me/local", json={"base_url": "http://127.0.0.1:11434"})
    assert good.status_code == 200

    client.put("/api/me/local", json={"offline": False})
    assert client.get("/api/me/local").json()["offline"] is False
