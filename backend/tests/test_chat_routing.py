"""Chat routes task messages to the related agents and shows them on the message."""
from __future__ import annotations

import time

from app import chat_router
from app.agents import specs

from .conftest import requires_git


def _ids(message: str) -> list[str]:
    return [item["agent_id"] for item in chat_router.route(message, specs.BUILTIN_AGENTS)["assignments"]]


def test_question_gets_no_assignment() -> None:
    routed = chat_router.route("Explain how this project is structured", specs.BUILTIN_AGENTS)
    assert routed["kind"] == "question"
    assert routed["assignments"] == []
    assert chat_router.route("How does login work?", specs.BUILTIN_AGENTS)["assignments"] == []


def test_task_is_split_across_related_agents() -> None:
    ids = _ids("Add a health check endpoint with a test")
    assert ids[0] == "manager"
    assert "coder-backend" in ids and "tester" in ids
    assert "coder-frontend" not in ids


def test_fix_and_ui_and_security_keywords() -> None:
    assert "debugger" in _ids("Fix the crash in the main module")
    ids = _ids("Add a dark mode button on the settings page")
    assert "coder-frontend" in ids
    ids = _ids("Secure the login with a password hash migration")
    assert {"manager", "security"}.issubset(set(ids))


def test_custom_agent_joins_when_named() -> None:
    roster = [
        *specs.BUILTIN_AGENTS,
        {"id": "payments-expert", "name": "Payments expert", "role": "Handles billing and invoices", "system_prompt": "You handle payments."},
    ]
    ids = [item["agent_id"] for item in chat_router.route("Add a test for the billing invoice flow", roster)["assignments"]]
    assert "payments-expert" in ids
    assert "tester" in ids


def test_chat_assignment_is_saved_and_returned(client, project) -> None:
    response = client.post("/api/chat", json={"project_id": project["id"], "message": "Add a health check endpoint with a test"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert [item["agent_id"] for item in data["assignments"]][0] == "manager"
    assert "### Backend coder" in data["content"]
    assert "### Tester" in data["content"]

    messages = client.get(f"/api/projects/{project['id']}/messages").json()
    user = next(m for m in messages if m["role"] == "user")
    assert "coder-backend" in user["meta"]
    assert "tester" in user["meta"]


def test_chat_question_stays_plain(client, project) -> None:
    response = client.post("/api/chat", json={"project_id": project["id"], "message": "What files are in this project?"})
    assert response.status_code == 200, response.text
    assert response.json()["assignments"] == []
    assert client.get(f"/api/projects/{project['id']}/chat-tasks").json() == []


def test_chat_task_appears_on_task_board(client, project) -> None:
    response = client.post("/api/chat", json={"project_id": project["id"], "message": "Add a health check endpoint with a test"})
    assert response.status_code == 200, response.text
    tasks = client.get(f"/api/projects/{project['id']}/chat-tasks").json()
    assert {"manager", "coder-backend", "tester"}.issubset({task["agent_id"] for task in tasks})
    assert all(task["status"] == "queued" and task["source"] == "chat" and task["run_id"] == "" for task in tasks)
    assert all("health check endpoint" in task["result"] for task in tasks)

    # A plain question adds no task.
    client.post("/api/chat", json={"project_id": project["id"], "message": "How does the server start?"})
    assert len(client.get(f"/api/projects/{project['id']}/chat-tasks").json()) == len(tasks)


def _wait_done(client, run_id: str, timeout: float = 40.0) -> dict:
    deadline = time.time() + timeout
    run: dict = {}
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("done", "failed", "stopped"):
            return run
        time.sleep(0.15)
    return run


def test_start_run_matches_chat_tasks(client, project) -> None:
    message = "Add a health check endpoint with a test"
    assert client.post("/api/chat", json={"project_id": project["id"], "message": message}).status_code == 200
    # A different request does not take the chat tasks.
    other = client.post("/api/runs", json={"project_id": project["id"], "request": "Add a log line", "mode": "autonomous"})
    assert other.status_code == 200, other.text
    _wait_done(client, other.json()["id"])
    assert all(task["run_id"] == "" for task in client.get(f"/api/projects/{project['id']}/chat-tasks").json())

    created = client.post("/api/runs", json={"project_id": project["id"], "request": message, "mode": "autonomous"})
    assert created.status_code == 200, created.text
    run_id = created.json()["id"]
    tasks = client.get(f"/api/projects/{project['id']}/chat-tasks").json()
    assert tasks and all(task["run_id"] == run_id for task in tasks)
    _wait_done(client, run_id)


@requires_git
def test_run_tasks_follow_the_chat_plan(client, project) -> None:
    message = "Add a health check endpoint with a test"
    client.post("/api/chat", json={"project_id": project["id"], "message": message})
    chat_agents = [t["agent_id"] for t in client.get(f"/api/projects/{project['id']}/chat-tasks").json()]
    assert chat_agents == ["manager", "coder-backend", "tester"]
    created = client.post("/api/runs", json={"project_id": project["id"], "request": message, "mode": "autonomous"})
    assert created.status_code == 200, created.text
    run_id = created.json()["id"]
    run = _wait_done(client, run_id)
    assert run["status"] == "done", run.get("error")
    tasks = run["tasks"]
    assert [t["agent_id"] for t in tasks] == ["manager", "coder-backend", "tester"]
    assert [t["title"] for t in tasks] == ["Plan and assign the work", "Build the backend part", "Add and run tests"]
    assert all(t["status"] == "done" for t in tasks)


@requires_git
def test_run_from_chat_with_extra_agents(client, project) -> None:
    """Chat assigns debugger and security; the run creates their tasks too and skips other agents."""
    message = "Fix the login crash"
    client.post("/api/chat", json={"project_id": project["id"], "message": message})
    chat_tasks = client.get(f"/api/projects/{project['id']}/chat-tasks").json()
    assert [t["agent_id"] for t in chat_tasks] == ["manager", "debugger", "security"]
    created = client.post("/api/runs", json={"project_id": project["id"], "request": message, "mode": "autonomous"})
    assert created.status_code == 200, created.text
    run = _wait_done(client, created.json()["id"])
    assert run["status"] == "done", run.get("error")
    assert [t["agent_id"] for t in run["tasks"]] == ["manager", "debugger", "security"]
    assert [t["title"] for t in run["tasks"]] == ["Plan and assign the work", "Find and fix the cause", "Check security"]
    assert all(t["status"] == "done" for t in run["tasks"])
