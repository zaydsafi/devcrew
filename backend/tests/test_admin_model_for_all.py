"""Tests for the optional admin-assigned model for all users."""
from __future__ import annotations

import asyncio

from app import db, userdata
from app.orchestrator import engine


def _make_run(user_id: str, tmp_path) -> str:
    db.init_db()
    folder = tmp_path / f"amfa-{user_id}"
    folder.mkdir()
    project_id = db.new_id()
    stamp = db.now()
    db.insert("projects", {
        "id": project_id, "name": "amfa", "path": str(folder),
        "team_id": "default", "created_at": stamp, "last_opened_at": stamp, "archived": 0,
    })
    run_id = db.new_id()
    db.insert("runs", {
        "id": run_id, "project_id": project_id, "request": "test",
        "mode": "act", "status": "queued", "stage": "", "state": "{}", "error": "",
        "tokens": 0, "cost": 0.0, "created_at": stamp, "updated_at": stamp,
        "workflow_id": "", "user_id": user_id,
    })
    return run_id


def test_admin_can_enable_admin_model_for_all(client) -> None:
    response = client.put("/api/settings", json={
        "default_agent_model": "admin/forced-model",
        "admin_model_for_all": True,
    })
    assert response.status_code == 200, response.text
    settings = client.get("/api/settings").json()
    assert settings["admin_model_for_all"] is True
    assert settings["default_agent_model"] == "admin/forced-model"

    # Turning it off again works.
    off = client.put("/api/settings", json={"admin_model_for_all": False})
    assert off.status_code == 200, off.text
    assert client.get("/api/settings").json()["admin_model_for_all"] is False


def test_runs_use_admin_model_when_enabled(tmp_path) -> None:
    db.init_db()
    user_id = "amfa-user"
    userdata.set_preferences(user_id, model="user/own-model")
    db.set_settings({"default_agent_model": "admin/forced-model", "admin_model_for_all": True})

    run_id = _make_run(user_id, tmp_path)
    eng = engine.RunEngine(run_id)
    primary, _ = eng._models_for("manager")
    assert primary == "admin/forced-model", primary


def test_runs_use_user_model_when_disabled(tmp_path) -> None:
    db.init_db()
    user_id = "amfa-user2"
    userdata.set_preferences(user_id, model="user/own-model")
    db.set_settings({"default_agent_model": "admin/forced-model", "admin_model_for_all": False})

    run_id = _make_run(user_id, tmp_path)
    eng = engine.RunEngine(run_id)
    primary, _ = eng._models_for("manager")
    assert primary == "user/own-model", primary


def test_offline_mode_still_uses_local_model(tmp_path) -> None:
    db.init_db()
    user_id = "amfa-offline"
    userdata.set_preferences(user_id, model="user/own-model")
    userdata.set_offline_mode(user_id, True)
    db.set_settings({"default_agent_model": "admin/forced-model", "admin_model_for_all": True})

    run_id = _make_run(user_id, tmp_path)
    userdata.set_current_user(user_id)
    eng = engine.RunEngine(run_id)
    primary, _ = eng._models_for("manager")
    # Offline mode wins: the account's local model is used.
    assert primary == "user/own-model", primary
    userdata.set_offline_mode(user_id, False)
