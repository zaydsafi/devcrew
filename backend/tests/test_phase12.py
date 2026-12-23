"""Tests for teams (shared project spaces per team) and the headless browser tool."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from .conftest import BACKEND


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _start_auth_server():
    home = tempfile.mkdtemp(prefix="devcrew-teams-")
    port = _free_port()
    env = os.environ.copy()
    env.update({"DEVCREW_HOME": home, "DEVCREW_FAKE": "1", "DEVCREW_NO_DOCKER": "1", "DEVCREW_AUTH": "1", "DEVCREW_SCHEDULER_SECONDS": "3600"})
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
        raise AssertionError("Team test server did not start")
    return process, log, base


def test_team_project_separation_roles_and_webhooks(tmp_path: Path) -> None:
    process, log, base = _start_auth_server()
    try:
        dir_a = tmp_path / "project-a"
        dir_b = tmp_path / "project-b"
        dir_a.mkdir()
        dir_b.mkdir()
        with httpx.Client(base_url=base, timeout=20) as admin:
            assert admin.post("/api/auth/setup", json={"username": "boss", "password": "boss-pass-123"}).status_code == 200
            admin.put("/api/settings", json={"demo_mode": True})
            teams = admin.get("/api/teams").json()
            assert any(team["id"] == "default" for team in teams)
            team_b = admin.post("/api/teams", json={"name": "Team B"}).json()
            team_b_id = team_b["id"]
            assert team_b["name"] == "Team B"

            # Default team: member_a. Team B: member_b and viewer_b.
            assert admin.post("/api/users", json={"username": "member_a", "password": "member-a-pass", "role": "member", "team_id": "default"}).status_code == 200
            member_b_row = admin.post("/api/users", json={"username": "member_b", "password": "member-b-pass", "role": "member", "team_id": team_b_id})
            assert member_b_row.status_code == 200 and member_b_row.json()["team_id"] == team_b_id
            viewer_b_row = admin.post("/api/users", json={"username": "viewer_b", "password": "viewer-b-pass", "role": "viewer", "team_id": team_b_id})
            assert viewer_b_row.status_code == 200
            assert admin.post("/api/users", json={"username": "badteam", "password": "bad-team-pass", "team_id": "nope"}).status_code == 400

            project_a = admin.post("/api/projects/open", json={"path": str(dir_a), "team_id": "default"}).json()
            project_b = admin.post("/api/projects/open", json={"path": str(dir_b), "team_id": team_b_id}).json()
            assert project_a["team_id"] == "default" and project_b["team_id"] == team_b_id
            all_projects = admin.get("/api/projects").json()
            assert {p["id"] for p in all_projects} >= {project_a["id"], project_b["id"]}

        with httpx.Client(base_url=base, timeout=20) as member_a:
            assert member_a.post("/api/auth/login", json={"username": "member_a", "password": "member-a-pass"}).status_code == 200
            visible = {p["id"] for p in member_a.get("/api/projects").json()}
            assert project_a["id"] in visible and project_b["id"] not in visible
            # Other-team project access is blocked for paths, queries and bodies.
            assert member_a.get(f"/api/projects/{project_b['id']}/tree").status_code == 403
            assert member_a.get(f"/api/files?project_id={project_b['id']}&path=README.md").status_code == 403
            assert member_a.get(f"/api/runs?project_id={project_b['id']}").status_code == 403
            assert member_a.post("/api/runs", json={"project_id": project_b["id"], "request": "x", "mode": "act"}).status_code == 403
            assert member_a.post("/api/memories", json={"project_id": project_b["id"], "content": "x"}).status_code == 403
            assert member_a.post("/api/documents", json={"project_id": project_b["id"], "name": "x.md", "content": "x"}).status_code == 403
            assert member_a.post("/api/schedules", json={"project_id": project_b["id"], "request": "x", "interval_minutes": 60}).status_code == 403
            assert member_a.put(f"/api/projects/{project_b['id']}", json={"team_id": "default"}).status_code == 403
            # Own project works.
            assert member_a.get(f"/api/projects/{project_a['id']}/tree").status_code == 200
            assert member_a.put("/api/files", json={"project_id": project_a["id"], "path": "note.txt", "content": "hello"}).status_code == 200
            assert member_a.post("/api/agent-messages", json={"project_id": project_a["id"], "content": "hi team"}).status_code == 200
            schedule = member_a.post("/api/schedules", json={"project_id": project_a["id"], "request": "scheduled own", "interval_minutes": 60, "enabled": False})
            assert schedule.status_code == 200, schedule.text
            schedule_id = schedule.json()["id"]
            assert member_a.get("/api/schedules").json()[0]["id"] == schedule_id
            # Non-admin cannot change global webhooks, MCP servers or plugins; teams list is only their own.
            assert member_a.post("/api/webhooks", json={"url": "http://127.0.0.1:9/h"}).status_code == 403
            assert member_a.post("/api/plugins", json={"name": "x", "code": "def call(tool, args):\n    return 'x'\n"}).status_code == 403
            assert [t["id"] for t in member_a.get("/api/teams").json()] == ["default"]
            assert member_a.post("/api/teams", json={"name": "Own team"}).status_code == 403

        with httpx.Client(base_url=base, timeout=20) as member_b:
            assert member_b.post("/api/auth/login", json={"username": "member_b", "password": "member-b-pass"}).status_code == 200
            visible = {p["id"] for p in member_b.get("/api/projects").json()}
            assert project_b["id"] in visible and project_a["id"] not in visible
            assert member_b.get(f"/api/projects/{project_a['id']}/tree").status_code == 403
            assert member_b.get(f"/api/runs/{project_b['id']}").status_code in (403, 404)
            # Cannot see or touch the other team's schedule.
            assert member_b.post(f"/api/schedules/{schedule_id}/run-now").status_code == 403
            assert member_b.delete(f"/api/schedules/{schedule_id}").status_code == 403
            assert member_b.get("/api/schedules").json() == []

        with httpx.Client(base_url=base, timeout=20) as viewer_b:
            assert viewer_b.post("/api/auth/login", json={"username": "viewer_b", "password": "viewer-b-pass"}).status_code == 200
            assert {p["id"] for p in viewer_b.get("/api/projects").json()} == {project_b["id"]}
            assert viewer_b.post("/api/projects/open", json={"path": str(dir_a)}).status_code == 403

        with httpx.Client(base_url=base, timeout=20) as admin:
            assert admin.post("/api/auth/login", json={"username": "boss", "password": "boss-pass-123"}).status_code == 200
            assert len(admin.get("/api/teams").json()) == 2
            # A team with projects cannot be deleted.
            assert admin.delete(f"/api/teams/{team_b_id}").status_code == 400
            # Move project B to the default team: member_a now sees it, member_b loses it.
            moved = admin.put(f"/api/projects/{project_b['id']}", json={"team_id": "default"})
            assert moved.status_code == 200 and moved.json()["team_id"] == "default"
        with httpx.Client(base_url=base, timeout=20) as member_a:
            assert member_a.post("/api/auth/login", json={"username": "member_a", "password": "member-a-pass"}).status_code == 200
            assert project_b["id"] in {p["id"] for p in member_a.get("/api/projects").json()}
        with httpx.Client(base_url=base, timeout=20) as member_b:
            assert member_b.post("/api/auth/login", json={"username": "member_b", "password": "member-b-pass"}).status_code == 200
            assert member_b.get("/api/projects").json() == []
        with httpx.Client(base_url=base, timeout=20) as admin:
            assert admin.post("/api/auth/login", json={"username": "boss", "password": "boss-pass-123"}).status_code == 200
            # Users still in the team block deletion until they are moved.
            assert admin.delete(f"/api/teams/{team_b_id}").status_code == 400
            assert admin.put(f"/api/users/{member_b_row.json()['id']}", json={"team_id": "default"}).status_code == 200
            assert admin.put(f"/api/users/{viewer_b_row.json()['id']}", json={"team_id": "default"}).status_code == 200
            assert admin.delete(f"/api/teams/{team_b_id}").status_code == 200
            audit_actions = [row["action"] for row in admin.get("/api/audit?limit=200").json()]
            assert "PUT /api/projects/" + project_b["id"] in audit_actions
            assert "POST /api/teams" in audit_actions
    finally:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()


# ------------------------------------------------------------------ browser agent
PAGE = """<!doctype html>
<html><head><title>Browser Test Page</title></head>
<body>
<h1>Hello Browser</h1>
<button id="btn" onclick="document.getElementById('out').innerText='clicked ok'">Click me</button>
<form onsubmit="event.preventDefault(); document.getElementById('out').innerText='echo:'+document.getElementById('name').value">
  <input id="name" />
  <button id="go" type="submit">Go</button>
</form>
<div id="out">start</div>
<a href="/second.html">Second page</a>
</body></html>
"""


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = PAGE if self.path != "/second.html" else "<html><head><title>Second</title></head><body>second page</body></html>"
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:  # noqa: D401
        return


def test_browser_agent_read_click_fill_and_allow_list(client) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/"
    try:
        read = client.post("/api/tools/browser", json={"action": "read", "url": url})
        if read.status_code == 400:
            detail = str(read.json().get("detail", ""))
            if "Playwright" in detail or "Chromium" in detail:
                pytest.skip("Playwright/Chromium is not available in this environment: " + detail[:160])
        assert read.status_code == 200, read.text
        page = read.json()
        assert page["title"] == "Browser Test Page"
        assert "Hello Browser" in page["text"]
        assert any(link["href"].endswith("/second.html") for link in page["links"])

        clicked = client.post("/api/tools/browser", json={"action": "click", "url": url, "selector": "#btn"})
        assert clicked.status_code == 200, clicked.text
        assert "clicked ok" in clicked.json()["text"]

        filled = client.post("/api/tools/browser", json={"action": "fill", "url": url, "selector": "#name", "value": "Ada", "submit_selector": "#go"})
        assert filled.status_code == 200, filled.text
        assert "echo:Ada" in filled.json()["text"]

        missing = client.post("/api/tools/browser", json={"action": "click", "url": url, "selector": "#does-not-exist"})
        assert missing.status_code == 400 and "Could not click" in missing.json()["detail"]
        no_selector = client.post("/api/tools/browser", json={"action": "click", "url": url})
        assert no_selector.status_code == 400

        client.put("/api/settings", json={"network_allow_list": ["example.com"]})
        blocked = client.post("/api/tools/browser", json={"action": "read", "url": url})
        assert blocked.status_code == 400 and "allow list" in blocked.json()["detail"]
        client.put("/api/settings", json={"network_allow_list": []})
    finally:
        server.shutdown()
        server.server_close()
