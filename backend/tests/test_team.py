"""Tests for the team features: agent builder, workflow builder, templates, steering, knowledge, monitoring and backup."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from .conftest import BACKEND, requires_git


def _wait(client, run_id: str, statuses: set[str], timeout: float = 45.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = client.get(f"/api/runs/{run_id}").json()
        if last["status"] in statuses:
            return last
        time.sleep(0.15)
    raise AssertionError(f"Run {run_id} stayed in {last.get('status')} (stage {last.get('stage')}): {last.get('error')}")


def _approve(client, run_id: str, times: int = 1) -> None:
    for _ in range(times):
        pending = [a for a in client.get("/api/approvals", params={"status": "pending"}).json() if a["run_id"] == run_id]
        assert pending, "expected a pending approval"
        assert client.post(f"/api/approvals/{pending[0]['id']}/decide", json={"decision": "approve"}).status_code == 200


def _workflow_body(name: str = "Test flow") -> dict:
    return {
        "name": name,
        "description": "test",
        "graph": {"nodes": [
            {"id": "n1", "title": "Requirements", "agent_id": "analyst", "type": "agent", "depends_on": [], "repeat": 1, "x": 40, "y": 40},
            {"id": "n2", "title": "Backend", "agent_id": "coder-backend", "type": "agent", "depends_on": ["n1"], "repeat": 1, "x": 280, "y": 40},
            {"id": "n3", "title": "Approve", "agent_id": "manager", "type": "approval", "depends_on": ["n2"], "repeat": 1, "x": 520, "y": 40},
        ]},
    }


# ------------------------------------------------------------------ agent builder
def test_agent_builder_crud(client) -> None:
    created = client.post("/api/agents", json={
        "name": "Docs checker", "role": "Checks docs", "system_prompt": "Check documentation for missing steps.",
        "tools": ["read_file", "list_files"], "output": "text",
    })
    assert created.status_code == 200, created.text
    agent = created.json()
    assert agent["builtin"] == 0 and agent["id"] == "docs-checker"
    assert agent["permissions"]["can_write_files"] is False

    updated = client.put(f"/api/agents/{agent['id']}", json={"role": "Checks docs and links", "tools": ["read_file", "write_file"]})
    assert updated.status_code == 200
    assert updated.json()["role"] == "Checks docs and links"
    assert updated.json()["permissions"]["can_write_files"] is True

    bad_tools = client.put(f"/api/agents/{agent['id']}", json={"tools": ["shell_everything"]})
    assert bad_tools.status_code == 400

    cloned = client.post(f"/api/agents/{agent['id']}/clone")
    assert cloned.status_code == 200 and cloned.json()["id"] != agent["id"]

    exported = client.get("/api/agents/export").json()
    assert any(a["name"] == "Docs checker" for a in exported["agents"])
    imported = client.post("/api/agents/import", json={"agents": [{"name": "Imported agent", "role": "Helper", "system_prompt": "Help."}]})
    assert imported.status_code == 200 and imported.json()[0]["name"] == "Imported agent"

    # Built-in agents are protected
    assert client.delete("/api/agents/analyst").status_code == 400
    assert client.delete(f"/api/agents/{agent['id']}").status_code == 200
    assert client.delete("/api/agents/docs-checker").status_code == 404


# ------------------------------------------------------------------ workflow builder
def test_workflow_validation_and_crud(client) -> None:
    # Unknown agent
    bad_agent = _workflow_body()
    bad_agent["graph"]["nodes"][0]["agent_id"] = "ghost"
    assert client.post("/api/workflows", json=bad_agent).status_code == 400

    # Cycle
    cyc = _workflow_body()
    cyc["graph"]["nodes"][0]["depends_on"] = ["n2"]
    response = client.post("/api/workflows", json=cyc)
    assert response.status_code == 400 and "loop" in response.json()["detail"].lower()

    # Missing dependency
    missing = _workflow_body()
    missing["graph"]["nodes"][2]["depends_on"] = ["nope"]
    assert client.post("/api/workflows", json=missing).status_code == 400

    # Empty
    assert client.post("/api/workflows", json={"name": "Empty", "graph": {"nodes": []}}).status_code == 400

    # Built-in template is protected from edits
    assert client.put("/api/workflows/tpl-web", json=_workflow_body()).status_code == 400
    assert client.delete("/api/workflows/tpl-web").status_code == 400

    created = client.post("/api/workflows", json=_workflow_body("My flow"))
    assert created.status_code == 200, created.text
    workflow = created.json()
    assert workflow["node_count"] == 3 and workflow["builtin"] == 0

    updated = client.put(f"/api/workflows/{workflow['id']}", json=_workflow_body("My flow v2"))
    assert updated.status_code == 200 and updated.json()["name"] == "My flow v2"

    cloned = client.post(f"/api/workflows/{workflow['id']}/clone").json()
    assert cloned["id"] != workflow["id"]

    from_template = client.post("/api/workflows/from-template", json={"template_id": "tpl-api"})
    assert from_template.status_code == 200 and from_template.json()["builtin"] == 0

    templates = client.get("/api/templates").json()
    assert {"tpl-web", "tpl-mobile", "tpl-desktop", "tpl-api", "tpl-bugfix"} <= {t["id"] for t in templates}

    assert client.delete(f"/api/workflows/{workflow['id']}").status_code == 200
    assert client.get(f"/api/workflows/{workflow['id']}").status_code == 404


# ------------------------------------------------------------------ workflow runs
@requires_git
def test_workflow_run_executes_nodes_and_merges(client, project) -> None:
    workflow = client.post("/api/workflows", json=_workflow_body("Runner")).json()
    created = client.post("/api/runs", json={
        "project_id": project["id"], "request": "Add a demo feature", "mode": "workflow", "workflow_id": workflow["id"],
    })
    assert created.status_code == 200, created.text
    run_id = created.json()["id"]

    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    by_title = {t["title"]: t for t in waiting["tasks"]}
    assert by_title["Requirements"]["status"] == "done"
    assert by_title["Backend"]["status"] == "done"
    assert by_title["Approve"]["status"] == "needs_approval"
    assert any(m["from_agent"] == "analyst" for m in waiting["messages"])
    # Files from the coder node reached the run branch, not yet main.
    assert waiting["branch"].startswith("devcrew/run-")

    # Approve the workflow's approval step, then the final merge gate.
    _approve(client, run_id)
    merge_wait = _wait(client, run_id, {"needs_approval", "failed", "done"})
    assert merge_wait["status"] == "needs_approval", merge_wait["error"]
    assert any(a["kind"] == "merge" and a["status"] == "pending" for a in merge_wait["approvals"])
    _approve(client, run_id)
    done = _wait(client, run_id, {"done", "failed"})
    assert done["status"] == "done", done["error"]
    root = Path(project["path"])
    assert (root / "devcrew_demo" / "backend.md").exists()
    assert (root / "devcrew_demo" / "backend.md").read_text("utf-8").startswith("# Demo output")


def test_workflow_mode_requires_saved_workflow(client, project) -> None:
    response = client.post("/api/runs", json={"project_id": project["id"], "request": "x", "mode": "workflow", "workflow_id": "missing"})
    assert response.status_code == 400


# ------------------------------------------------------------------ modes, steering, messages
@requires_git
def test_autonomous_mode_skips_approvals(client, project) -> None:
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Autonomous demo", "mode": "autonomous"}).json()["id"]
    done = _wait(client, run_id, {"done", "failed"})
    assert done["status"] == "done", done["error"]
    assert not [a for a in done["approvals"] if a["kind"] in ("command", "merge") and a["status"] == "pending"]
    assert (Path(project["path"]) / "devcrew_demo" / "demo-backend-task.md").exists()


@requires_git
def test_plan_mode_pauses_after_planning(client, project) -> None:
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Planned demo", "mode": "plan"}).json()["id"]
    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    pending = [a for a in waiting["approvals"] if a["status"] == "pending"]
    assert pending[0]["kind"] == "plan"
    assert len(pending[0]["payload"]["tasks"]) == 2
    _approve(client, run_id)
    then = _wait(client, run_id, {"needs_approval", "failed"})
    assert then["status"] == "needs_approval", then["error"]
    _approve(client, run_id)
    final = _wait(client, run_id, {"done", "failed"})
    assert final["status"] == "done", final["error"]


@requires_git
def test_live_steering_and_team_messages(client, project) -> None:
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Steered demo", "mode": "act"}).json()["id"]
    steer = client.post(f"/api/runs/{run_id}/steer", json={"agent_id": "coder-backend", "message": "Use small functions."})
    assert steer.status_code == 200
    posted = client.post("/api/agent-messages", json={"project_id": project["id"], "run_id": run_id, "to_agent": "*", "content": "Keep it simple."})
    assert posted.status_code == 200

    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    contents = [m["content"] for m in waiting["messages"]]
    assert any("Use small functions." in c for c in contents)
    assert any(m["from_agent"] == "coder-backend" for m in waiting["messages"])
    board = client.get(f"/api/projects/{project['id']}/board", params={"run_id": run_id}).json()
    assert any(m["from_agent"] == "user" for m in board)
    client.post(f"/api/runs/{run_id}/stop")
    _wait(client, run_id, {"stopped"})


def test_stop_all_runs(client, project) -> None:
    assert client.post("/api/runs/stop-all").status_code == 200


# ------------------------------------------------------------------ per-task tests and retries
@requires_git
def test_coder_task_runs_existing_tests_in_worktree(client, project) -> None:
    root = Path(project["path"])
    (root / "tests").mkdir()
    (root / "tests" / "test_existing.py").write_text("def test_ok():\n    assert True\n", "utf-8")
    client.put("/api/settings", json={"max_task_retries": 1})
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Demo with existing tests", "mode": "act"}).json()["id"]
    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    coder_tasks = [t for t in waiting["tasks"] if t["agent_id"].startswith("coder-")]
    assert coder_tasks
    for task in coder_tasks:
        assert task["attempts"] == 1
        assert "pytest" in task["logs"] and "passed" in task["logs"]
    per_task_results = [t for t in waiting["tests"] if t["task_id"] in {c["id"] for c in coder_tasks}]
    assert len(per_task_results) >= 2 and all(t["passed"] == 1 for t in per_task_results)
    client.post(f"/api/runs/{run_id}/stop")
    _wait(client, run_id, {"stopped"})


# ------------------------------------------------------------------ knowledge, prompts, monitoring, backup, CLI
def test_documents_and_prompts(client, project) -> None:
    doc = client.post("/api/documents", json={"project_id": project["id"], "name": "API notes.md", "content": "All endpoints return JSON."})
    assert doc.status_code == 200
    docs = client.get("/api/documents", params={"project_id": project["id"]}).json()
    assert docs[0]["name"] == "API notes.md" and docs[0]["chars"] > 0
    client.delete(f"/api/documents/{docs[0]['id']}")
    assert client.get("/api/documents", params={"project_id": project["id"]}).json() == []

    prompts = client.get("/api/prompts").json()
    assert len(prompts) >= 4
    created = client.post("/api/prompts", json={"title": "My prompt", "body": "Do the thing.", "tags": "mine"}).json()
    assert client.delete(f"/api/prompts/{created['id']}").status_code == 200
    assert client.delete("/api/prompts/pr-review").status_code == 400


@requires_git
def test_usage_dashboard_fields(client, project) -> None:
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Dashboard demo", "mode": "autonomous"}).json()["id"]
    assert _wait(client, run_id, {"done", "failed"})["status"] == "done"
    summary = client.get("/api/usage/summary").json()
    assert summary["runs"]["total"] >= 1
    assert 0.0 <= summary["runs"]["success_rate"] <= 100.0
    assert "avg_seconds" in summary["runs"] and summary["tasks"]["done"] >= 1
    assert isinstance(summary["failed_runs"], list)


def test_backup_export_and_import(client) -> None:
    client.post("/api/agents", json={"name": "Backup agent", "role": "Helper", "system_prompt": "Help with backups."})
    client.post("/api/workflows", json=_workflow_body("Backup flow"))
    data = client.get("/api/backup/export").json()
    assert any(a["name"] == "Backup agent" for a in data["agents"])
    assert any(w["name"] == "Backup flow" for w in data["workflows"])
    assert "settings" in data
    before = len(client.get("/api/agents").json())
    result = client.post("/api/backup/import", json={"agents": data["agents"][:1], "workflows": data["workflows"][:1], "settings": {"max_parallel_agents": 2}})
    assert result.status_code == 200, result.text
    assert result.json()["restored"]["agents"] == 1
    assert len(client.get("/api/agents").json()) == before + 1
    assert client.get("/api/settings").json()["max_parallel_agents"] == 2
    # Bad import is rejected with a clear error
    bad = client.post("/api/backup/import", json={"workflows": [{"name": "Bad", "graph": {"nodes": [{"id": "a", "agent_id": "ghost", "type": "agent"}]}}]})
    assert bad.status_code == 400


def test_cli_lists_projects(client, project) -> None:
    cli = BACKEND.parent / "cli" / "devcrew.py"
    result = subprocess.run([sys.executable, str(cli), "--url", str(client.base_url), "projects"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert project["id"] in result.stdout
