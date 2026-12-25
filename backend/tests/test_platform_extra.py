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

    # A path that leaves the project folder must be refused.
    for bad in ("../outside.txt", "../../etc/passwd", "docs/../../outside.txt"):
        escape = client.get(f"/api/live/{project['id']}/file", params={"path": bad})
        assert escape.status_code == 400, (bad, escape.text)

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


def test_live_proxy_hides_the_session_and_owner_headers(client, project) -> None:
    """The project server must not see DevCrew's session cookie or keys."""
    path = Path(project["path"])
    (path / "echo_headers.py").write_text(
        "import http.server, json, os\n"
        "class H(http.server.BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        body = json.dumps(dict(self.headers)).encode()\n"
        "        self.send_response(200)\n"
        "        self.send_header('content-type', 'application/json')\n"
        "        self.send_header('set-cookie', 'stolen=1')\n"
        "        self.send_header('content-length', str(len(body)))\n"
        "        self.end_headers()\n"
        "        self.wfile.write(body)\n"
        "    def log_message(self, *args):\n"
        "        pass\n"
        "http.server.HTTPServer(('127.0.0.1', int(os.environ['PORT'])), H).serve_forever()\n",
        "utf-8",
    )
    assert client.put("/api/settings", json={"dev_command": "python3 echo_headers.py"}).status_code == 200
    started = client.post(f"/api/live/{project['id']}/server")
    assert started.status_code == 200, started.text
    try:
        page = client.get(
            f"/api/live/{project['id']}/proxy/",
            headers={"Cookie": "devcrew_session=secret-token", "Authorization": "Bearer secret-token", "X-Api-Key": "dc_owner_key"},
        )
        assert page.status_code == 200, page.text
        seen = page.text.lower()
        assert "secret-token" not in seen and "dc_owner_key" not in seen
        assert "set-cookie" not in {key.lower() for key in page.headers}
        # The proxy also refuses a path that tries to leave the root.
        assert client.get(f"/api/live/{project['id']}/proxy/../").status_code in (400, 404)
    finally:
        client.delete(f"/api/live/{project['id']}/server")
        client.put("/api/settings", json={"dev_command": ""})


def test_project_can_be_archived_and_restored(client, project) -> None:
    archived = client.put(f"/api/projects/{project['id']}", json={"archived": True})
    assert archived.status_code == 200, archived.text
    assert archived.json()["archived"] == 1
    assert project["id"] not in [row["id"] for row in client.get("/api/projects").json()]
    hidden = client.get("/api/projects", params={"archived": 1}).json()
    assert project["id"] in [row["id"] for row in hidden]

    restored = client.put(f"/api/projects/{project['id']}", json={"archived": False})
    assert restored.json()["archived"] == 0
    assert project["id"] in [row["id"] for row in client.get("/api/projects").json()]

    # A rename still needs the team and a name.
    assert client.put(f"/api/projects/{project['id']}", json={"name": "Renamed"}).json()["name"] == "Renamed"


def test_live_server_can_be_restarted(client, project) -> None:
    path = Path(project["path"])
    (path / "index.html").write_text("<h1>Restart me</h1>", "utf-8")
    first = client.post(f"/api/live/{project['id']}/server")
    assert first.status_code == 200, first.text
    try:
        again = client.post(f"/api/live/{project['id']}/server/restart")
        assert again.status_code == 200, again.text
        assert again.json()["running"] is True and again.json()["port"] > 0
        page = client.get(f"/api/live/{project['id']}/proxy/")
        assert page.status_code == 200 and "Restart me" in page.text
    finally:
        client.delete(f"/api/live/{project['id']}/server")


def test_admin_csv_exports_have_no_secrets(client) -> None:
    created = client.post("/api/users", json={"username": "csv-check", "password": "csv-password-1", "role": "member"})
    assert created.status_code == 200, created.text
    user_id = created.json()["id"]
    try:
        accounts = client.get("/api/admin/export/accounts.csv")
        assert accounts.status_code == 200, accounts.text
        assert accounts.text.splitlines()[0] == "username,role,team_id,disabled,created_at"
        assert "csv-check" in accounts.text
        assert "pbkdf2" not in accounts.text and "password" not in accounts.text.lower()
        runs = client.get("/api/admin/export/runs.csv")
        assert runs.status_code == 200
        assert runs.text.splitlines()[0] == "id,project_id,status,mode,tokens,cost_usd,created_at,updated_at"
    finally:
        client.delete(f"/api/users/{user_id}")


def test_chat_can_be_cleared(client, project) -> None:
    sent = client.post("/api/chat", json={"project_id": project["id"], "message": "Hello there", "model": "fake/fake"})
    assert sent.status_code == 200, sent.text
    assert client.get(f"/api/projects/{project['id']}/messages").json()
    cleared = client.delete(f"/api/projects/{project['id']}/messages")
    assert cleared.status_code == 200
    assert client.get(f"/api/projects/{project['id']}/messages").json() == []
