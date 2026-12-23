"""API tests and full pipeline tests with the fake model and a real Git project."""
from __future__ import annotations

import shutil
import time
import uuid
from pathlib import Path

from .conftest import requires_git


def _wait(client, run_id: str, statuses: set[str], timeout: float = 40.0) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = client.get(f"/api/runs/{run_id}").json()
        if last["status"] in statuses:
            return last
        time.sleep(0.15)
    raise AssertionError(f"Run {run_id} stayed in {last.get('status')} (stage {last.get('stage')}), wanted {statuses}: {last.get('error')}")


def test_health_and_docs(client) -> None:
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/openapi.json").status_code == 200


def test_project_files_are_scoped(client, project) -> None:
    pid = project["id"]
    assert client.put("/api/files", json={"project_id": pid, "path": "hello.txt", "content": "hi"}).status_code == 200
    assert client.get("/api/files", params={"project_id": pid, "path": "hello.txt"}).json()["content"] == "hi"
    escape = client.put("/api/files", json={"project_id": pid, "path": "../evil.txt", "content": "x"})
    assert escape.status_code == 400
    missing = client.get("/api/files", params={"project_id": pid, "path": "nope.txt"})
    assert missing.status_code == 404
    tree = client.get(f"/api/projects/{pid}/tree").json()
    assert any(item["path"] == "hello.txt" for item in tree)


def test_new_project_and_search(client, tmp_path: Path) -> None:
    response = client.post("/api/projects/new", json={"name": "fresh-app", "parent_dir": str(tmp_path)})
    assert response.status_code == 200, response.text
    project = response.json()
    client.put("/api/files", json={"project_id": project["id"], "path": "src/calc.py", "content": "def add_numbers(a, b):\n    return a + b\n"})
    result = client.get(f"/api/projects/{project['id']}/search", params={"q": "add_numbers"}).json()
    assert result["symbol"][0]["path"] == "src/calc.py"
    assert "src/calc.py" in result["ranked"]


def test_new_project_with_empty_parent_dir(client) -> None:
    """No parent folder: the project goes in the DevCrew workspaces folder, which is created."""
    name = f"empty-parent-{uuid.uuid4().hex[:8]}"
    response = client.post("/api/projects/new", json={"name": name})
    assert response.status_code == 200, response.text
    try:
        project = response.json()
        folder = Path(project["path"])
        assert folder.name == name
        assert folder.is_dir()
        assert folder.parent.name == "workspaces"
    finally:
        client.delete(f"/api/projects/{response.json()['id']}")
        shutil.rmtree(Path(response.json()["path"]), ignore_errors=True)


def test_new_project_creates_a_missing_parent_folder(client, tmp_path: Path) -> None:
    """A parent folder that does not exist yet is created, not rejected."""
    parent = tmp_path / "not-yet" / "deeper"
    assert not parent.exists()
    response = client.post("/api/projects/new", json={"name": "nested-app", "parent_dir": str(parent)})
    assert response.status_code == 200, response.text
    project = response.json()
    folder = Path(project["path"])
    assert parent.is_dir()
    assert folder == (parent / "nested-app").resolve()
    assert folder.is_dir()
    client.delete(f"/api/projects/{project['id']}")


def test_workspace_then_project_inside_it(client) -> None:
    """A workspace is made first, then a project is made inside it."""
    name = f"team-space-{uuid.uuid4().hex[:8]}"
    created = client.post("/api/workspaces", json={"name": name})
    assert created.status_code == 200, created.text
    workspace = created.json()
    assert Path(workspace["path"]).is_dir()
    try:
        assert any(item["name"] == name for item in client.get("/api/workspaces").json())
        project = client.post("/api/projects/new", json={"name": "inside-app", "parent_dir": workspace["path"]})
        assert project.status_code == 200, project.text
        assert Path(project.json()["path"]).parent == Path(workspace["path"])
        assert Path(project.json()["path"]).is_dir()
        listed = client.get("/api/workspaces").json()
        assert any(item["name"] == name and item["projects"] == 1 for item in listed)
        client.delete(f"/api/projects/{project.json()['id']}")
    finally:
        shutil.rmtree(Path(workspace["path"]), ignore_errors=True)


def test_memory_crud(client, project) -> None:
    added = client.post("/api/memories", json={"project_id": project["id"], "kind": "rule", "content": "Use tabs"}).json()
    assert len(client.get("/api/memories", params={"project_id": project["id"]}).json()) == 1
    client.delete(f"/api/memories/{added['id']}")
    assert client.get("/api/memories", params={"project_id": project["id"]}).json() == []


def test_compare_demo(client) -> None:
    response = client.post("/api/compare", json={"request": "Write a function", "models": ["fake/a", "fake/b"]})
    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 2
    assert all(r["seconds"] >= 0 and r["error"] == "" for r in results)


@requires_git
def test_full_pipeline_needs_approval_then_merges(client, project) -> None:
    created = client.post("/api/runs", json={"project_id": project["id"], "request": "Add a demo feature"})
    assert created.status_code == 200, created.text
    run_id = created.json()["id"]

    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    # Pipeline order: every agent ran and the tests really passed.
    agents = [t["agent_id"] for t in waiting["tasks"]]
    for expected in ("analyst", "architect", "manager", "coder-backend", "coder-frontend", "tester", "reviewer", "security", "docs"):
        assert expected in agents, f"{expected} missing from {agents}"
    assert waiting["tests"] and waiting["tests"][-1]["passed"] == 1
    assert waiting["tests"][-1]["command"].endswith("pytest -q") or "pytest" in waiting["tests"][-1]["command"]
    assert waiting["tokens"] > 0
    pending = client.get("/api/approvals", params={"status": "pending"}).json()
    assert len(pending) == 1 and pending[0]["kind"] == "merge"
    # Before approval, the base branch (main) does not have the coder files, and the run waits on its own branch.
    import subprocess

    main_branch_root = Path(project["path"])
    on_main = subprocess.run(
        ["git", "-C", str(main_branch_root), "ls-tree", "-r", "--name-only", "main"],
        capture_output=True, text=True,
    ).stdout
    assert "devcrew_demo" not in on_main
    assert waiting["branch"].startswith("devcrew/run-")

    decided = client.post(f"/api/approvals/{pending[0]['id']}/decide", json={"decision": "approve"})
    assert decided.status_code == 200
    done = _wait(client, run_id, {"done", "failed"})
    assert done["status"] == "done", done["error"]
    assert (main_branch_root / "devcrew_demo" / "demo-backend-task.md").exists()
    assert (main_branch_root / "devcrew_demo" / "demo-frontend-task.md").exists()
    assert (main_branch_root / "tests" / "test_devcrew_demo.py").exists()
    assert (main_branch_root / "DEVCREW_DEMO_README.md").exists()
    events = client.get(f"/api/runs/{run_id}/events").json()
    assert any(e["type"] == "approval.request" for e in events)
    assert any(e["type"] == "tests.result" for e in events)


@requires_git
def test_reject_resets_the_project(client, project) -> None:
    created = client.post("/api/runs", json={"project_id": project["id"], "request": "Add another demo feature"})
    run_id = created.json()["id"]
    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    pending = client.get("/api/approvals", params={"status": "pending"}).json()
    client.post(f"/api/approvals/{pending[0]['id']}/decide", json={"decision": "reject"})
    stopped = _wait(client, run_id, {"stopped", "failed", "done"})
    assert stopped["status"] == "stopped"
    root = Path(project["path"])
    assert not (root / "devcrew_demo").exists()
    assert not (root / "tests" / "test_devcrew_demo.py").exists()
    assert not (root / "DEVCREW_DEMO_README.md").exists()


@requires_git
def test_command_approval_gate(client, project) -> None:
    client.put("/api/settings", json={"require_command_approval": True})
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Add gated demo"}).json()["id"]
    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    pending = client.get("/api/approvals", params={"status": "pending"}).json()
    assert pending and pending[0]["kind"] == "command"
    assert "pytest" in pending[0]["payload"]["command"]
    # Rejecting the command stops the run with no changes left behind.
    client.post(f"/api/approvals/{pending[0]['id']}/decide", json={"decision": "reject"})
    stopped = _wait(client, run_id, {"stopped", "failed", "done"})
    assert stopped["status"] == "stopped"
    assert not (Path(project["path"]) / "devcrew_demo").exists()


@requires_git
def test_stop_and_undo(client, project) -> None:
    run_id = client.post("/api/runs", json={"project_id": project["id"], "request": "Demo to undo"}).json()["id"]
    waiting = _wait(client, run_id, {"needs_approval", "failed"})
    assert waiting["status"] == "needs_approval", waiting["error"]
    assert client.post(f"/api/runs/{run_id}/stop").status_code == 200
    stopped = _wait(client, run_id, {"stopped"})
    assert stopped["status"] == "stopped"
    assert not (Path(project["path"]) / "devcrew_demo").exists()


def test_run_errors_are_clear(client) -> None:
    assert client.post("/api/runs", json={"project_id": "missing", "request": "x"}).status_code == 404
    assert client.post("/api/approvals/missing/decide", json={"decision": "approve"}).status_code == 404
    assert client.get("/api/runs/missing").status_code == 404
