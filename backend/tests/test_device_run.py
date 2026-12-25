"""The run engine sends a device action when the user allowed a device."""
from __future__ import annotations

import asyncio

from app import db, devices
from app.orchestrator import engine


def _project(tmp_path) -> str:
    db.init_db()
    folder = tmp_path / "device-project"
    folder.mkdir(exist_ok=True)
    project_id = db.new_id()
    db.insert("projects", {
        "id": project_id, "name": "device-project", "path": str(folder),
        "team_id": "default", "created_at": db.now(), "last_opened_at": db.now(), "archived": 0,
    })
    return project_id


def _run(project_id: str, user_id: str) -> str:
    run_id = db.new_id()
    timestamp = db.now()
    db.insert("runs", {
        "id": run_id, "project_id": project_id, "request": "Check the home page on my phone",
        "mode": "act", "status": "running", "stage": "device", "state": "{}", "error": "",
        "tokens": 0, "cost": 0.0, "created_at": timestamp, "updated_at": timestamp,
        "workflow_id": "", "user_id": user_id,
    })
    return run_id


def _stage(run_id: str) -> str:
    return asyncio.run(engine.RunEngine(run_id).stage_device())


def test_device_stage_queues_a_command_and_records_the_result(tmp_path) -> None:
    project_id = _project(tmp_path)
    device, _token = devices.create_device("user-a", "Test phone", "phone")
    devices.update_device("user-a", device["id"], {"allowed": True})
    run_id = _run(project_id, "user-a")
    db.set_settings({"device_wait_seconds": 0, "demo_mode": True})

    next_stage = asyncio.run(engine.RunEngine(run_id).stage_device())

    assert next_stage == "requirements"
    commands = db.query("SELECT * FROM device_commands WHERE run_id = ?", (run_id,))
    assert len(commands) == 1
    assert commands[0]["device_id"] == device["id"]
    assert commands[0]["action"] == "show_message"
    assert '"Check the home page on my phone"' in commands[0]["args"]

    tasks = db.query("SELECT * FROM tasks WHERE run_id = ?", (run_id,))
    assert any("Test phone" in task["title"] and task["status"] == "done" for task in tasks)
    assert any("has not answered yet" in (task["result"] or "") for task in tasks)

    state = db.query_one("SELECT state FROM runs WHERE id = ?", (run_id,))
    assert "device" in (state["state"] if state else "")
    events = db.query("SELECT type FROM events WHERE run_id = ? AND type = 'device.result'", (run_id,))
    assert events, "the run must show a device.result event"


def test_device_stage_waits_for_the_answer_and_keeps_it_in_the_run(tmp_path) -> None:
    project_id = _project(tmp_path)
    device, token = devices.create_device("user-b", "My laptop", "computer")
    devices.update_device("user-b", device["id"], {"allowed": True})
    run_id = _run(project_id, "user-b")
    db.set_settings({"device_wait_seconds": 3, "demo_mode": True})

    async def scenario() -> str:
        task = asyncio.create_task(asyncio.to_thread(_stage, run_id))
        for _ in range(60):
            await asyncio.sleep(0.1)
            queued = db.query("SELECT id FROM device_commands WHERE run_id = ?", (run_id,))
            if queued:
                devices.finish(token, queued[0]["id"], "Page is open on my laptop")
                break
        return await task

    assert asyncio.run(scenario()) == "requirements"

    tasks = db.query("SELECT result FROM tasks WHERE run_id = ?", (run_id,))
    assert any("Page is open on my laptop" in (task["result"] or "") for task in tasks)


def test_no_allowed_device_means_no_command(tmp_path) -> None:
    project_id = _project(tmp_path)
    devices.create_device("user-c", "Not allowed", "phone")  # permission stays off
    run_id = _run(project_id, "user-c")
    db.set_settings({"device_wait_seconds": 0, "demo_mode": True})

    next_stage = asyncio.run(engine.RunEngine(run_id).stage_device())

    assert next_stage == "requirements"
    assert db.query("SELECT id FROM device_commands WHERE run_id = ?", (run_id,)) == []
    assert db.query("SELECT id FROM tasks WHERE run_id = ?", (run_id,)) == []
