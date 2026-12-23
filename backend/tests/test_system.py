"""System status and activity feed tests."""
from __future__ import annotations

from pathlib import Path


def test_system_info_has_no_secrets(client) -> None:
    client.put("/api/providers/openrouter/key", json={"key": "sk-or-hidden-value-999"})
    response = client.get("/api/system/info")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["version"]
    assert body["uptime_seconds"] >= 0
    assert "projects" in body["counts"] and "workspaces" in body["counts"]
    assert body["db_size_bytes"] > 0
    text = str(body)
    assert "sk-or-hidden-value-999" not in text
    assert "openrouter" in body["providers_ready"]


def test_activity_feed_reports_a_run(client, project) -> None:
    created = client.post(
        "/api/runs",
        json={"project_id": project["id"], "request": "Add a status page", "mode": "act"},
    )
    assert created.status_code == 200, created.text
    response = client.get(f"/api/system/activity?project_id={project['id']}")
    assert response.status_code == 200
    items = response.json()["items"]
    assert any(item["kind"] == "run" and "Add a status page" in item["title"] for item in items)
    assert all("project_id" in item and "created_at" in item for item in items)
    # A project filter must not show another project's events.
    other = client.post("/api/projects/new", json={"name": "activity-other"}).json()
    client.post("/api/runs", json={"project_id": other["id"], "request": "Other project work", "mode": "act"})
    filtered = client.get(f"/api/system/activity?project_id={project['id']}").json()["items"]
    assert all("Other project work" not in item["title"] for item in filtered)
    client.delete(f"/api/projects/{other['id']}")


def test_project_stats_counts_files_tasks_and_last_run(client, project) -> None:
    root = Path(project["path"])
    (root / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "README.md").write_text("# Demo\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "skip.js").write_text("x\n", encoding="utf-8")

    created = client.post(
        "/api/runs",
        json={"project_id": project["id"], "request": "Build the demo page", "mode": "act"},
    )
    assert created.status_code == 200, created.text
    run_id = created.json()["id"]

    response = client.get(f"/api/system/project-stats?project_id={project['id']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["project_id"] == project["id"]
    assert body["files"] == 2  # node_modules is not counted
    assert set(body["tasks"]) == {"total", "done", "failed", "open"}
    assert body["tasks"]["total"] >= 0
    assert body["last_run"] is not None
    assert body["last_run"]["id"] == run_id
    assert body["last_run"]["request"] == "Build the demo page"
    assert body["last_test"] is None or "passed" in body["last_test"]
    assert client.get("/api/system/project-stats?project_id=missing-id").status_code == 404
