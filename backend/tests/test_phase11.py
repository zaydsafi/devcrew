"""Tests for the remaining phases: conflict resolution, model routing, embeddings,
secret scan, web/API/DB tools, MCP, plugins, evals, schedules, Git triggers,
webhooks, notifications, accounts, roles and the audit log.
"""
from __future__ import annotations

import asyncio
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

from .conftest import BACKEND, requires_git

from app.orchestrator import router as model_router
from app.orchestrator.merge import merge_with_resolver
from app.tools import embeddings, secret_scan

GIT_ID = ["-c", "user.name=Test", "-c", "user.email=test@localhost"]


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *GIT_ID, *args], cwd=str(cwd), capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait(client, run_id: str, statuses: set[str], timeout: float = 45.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = client.get(f"/api/runs/{run_id}").json()
        if last["status"] in statuses:
            return last
        time.sleep(0.15)
    raise AssertionError(f"Run {run_id} stayed in {last.get('status')} (stage {last.get('stage')}): {last.get('error')}")


# ------------------------------------------------------------------ units
def test_auto_model_routing_rules() -> None:
    settings = {"auto_route": False}
    assert model_router.pick(settings, "plan", "x", "agent-model", "fallback")[:2] == ("agent-model", "fallback")
    routed = {"auto_route": True, "route_cheap_model": "cheap/m", "route_strong_model": "strong/m", "route_private_model": "ollama/local"}
    assert model_router.pick(routed, "plan", "short", "agent-model")[:2] == ("strong/m", "agent-model")
    assert model_router.pick(routed, "debug", "short", "agent-model")[0] == "strong/m"
    assert model_router.pick(routed, "docs", "short", "agent-model")[0] == "cheap/m"
    assert model_router.pick(routed, "tests", "short", "agent-model")[0] == "cheap/m"
    # Long prompts count as hard code work; short ones use the cheap model.
    assert model_router.pick(routed, "code", "x" * 6000, "agent-model")[0] == "strong/m"
    assert model_router.pick(routed, "code", "add a small helper", "agent-model")[0] == "cheap/m"
    # Privacy mode overrides everything.
    assert model_router.pick({**routed, "privacy_mode": True}, "plan", "short", "agent-model")[:2] == ("ollama/local", "")


def test_embeddings_and_secret_scan_units(tmp_path: Path) -> None:
    assert embeddings.cosine(embeddings.embed("login session token"), embeddings.embed("login session token")) == pytest.approx(1.0, abs=1e-6)
    (tmp_path / "auth.py").write_text("def login_user(password):\n    session = create_session()\n    return session\n", "utf-8")
    (tmp_path / "styles.css").write_text("body { color: red; }\n", "utf-8")
    results = embeddings.semantic_search(tmp_path, "login session", limit=3)
    assert results and results[0]["path"] == "auth.py"

    assert secret_scan.scan_text('OPENAI_KEY = "sk-proj-abcdefghijklmnopqrstuvwxyz123456"') == [
        {"path": "", "line": 1, "kind": "openai_or_openrouter_key", "sample": "sk-p…3456"}
    ]
    assert secret_scan.scan_text('api_key = "your_api_key_here"') == []
    assert secret_scan.scan_text("# ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa") == []
    assert secret_scan.scan_text('password = "hunter2hunter2"   # devcrew-ignore') == []


@requires_git
def test_merge_conflict_resolution_and_failure(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("base\n", "utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "feature")
    (repo / "a.txt").write_text("feature side\n", "utf-8")
    _git(repo, "commit", "-qam", "feature")
    _git(repo, "checkout", "-q", "main")
    (repo / "a.txt").write_text("main side\n", "utf-8")
    _git(repo, "commit", "-qam", "main")

    seen: dict = {}

    async def resolver(conflicts: list[str], marked: str) -> dict[str, str]:
        seen["conflicts"] = conflicts
        seen["marked"] = marked
        return {"a.txt": "both sides\n"}

    logs: list[str] = []

    async def log(text: str, level: str) -> None:
        logs.append(text)

    result = asyncio.run(merge_with_resolver(str(repo), "feature", "merge feature", resolver, log))
    assert result["ok"] is True, result
    assert result["resolved"] == ["a.txt"]
    assert seen["conflicts"] == ["a.txt"] and "<<<<<<<" in seen["marked"]
    assert (repo / "a.txt").read_text("utf-8") == "both sides\n"
    assert any("Resolved merge conflict" in line for line in logs)

    # A resolver that gives up leaves the repo clean (merge aborted).
    _git(repo, "checkout", "-q", "-b", "feature2")
    (repo / "a.txt").write_text("feature2 side\n", "utf-8")
    _git(repo, "commit", "-qam", "feature2")
    _git(repo, "checkout", "-q", "main")
    (repo / "a.txt").write_text("main side 2\n", "utf-8")
    _git(repo, "commit", "-qam", "main2")

    async def no_resolution(conflicts: list[str], marked: str) -> None:
        return None

    failed = asyncio.run(merge_with_resolver(str(repo), "feature2", "merge feature2", no_resolution, None))
    assert failed["ok"] is False and failed["conflicts"] == ["a.txt"]
    assert _git(repo, "status", "--porcelain") == ""


@requires_git
def test_merge_of_a_branch_with_no_changes_is_not_a_conflict(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("base\n", "utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "branch", "empty")

    async def never(conflicts: list[str], marked: str) -> None:
        raise AssertionError("an empty branch must not ask for a conflict resolution")

    # A task branch with no new content is not a merge conflict.
    result = asyncio.run(merge_with_resolver(str(repo), "empty", "merge empty", never, None))
    assert result["ok"] is True, result
    assert _git(repo, "status", "--porcelain") == ""

    # A real Git failure without conflicts gives a clear reason, not "unknown files".
    broken = asyncio.run(merge_with_resolver(str(repo), "no-such-branch", "merge missing", never, None))
    assert broken["ok"] is False and broken["conflicts"] == []
    assert broken["reason"] and "unknown" not in broken["reason"]
    assert _git(repo, "status", "--porcelain") == ""


# ------------------------------------------------------------------ API
def test_semantic_search_and_secret_scan_endpoints(client, project) -> None:
    root = Path(project["path"])
    (root / "auth.py").write_text("def login(username, password):\n    token = create_session(username)\n    return token\n", "utf-8")
    (root / "notes.txt").write_text("Unrelated notes about colors and layout.\n", "utf-8")
    response = client.get(f"/api/projects/{project['id']}/semantic-search", params={"q": "login session token"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "hashed embeddings" in body["method"]
    assert body["results"] and body["results"][0]["path"] == "auth.py"

    clean = client.get(f"/api/projects/{project['id']}/secret-scan").json()
    assert clean["count"] == 0
    (root / "config.py").write_text('GITHUB_TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n', "utf-8")
    scan = client.get(f"/api/projects/{project['id']}/secret-scan").json()
    assert scan["count"] == 1 and scan["findings"][0]["path"] == "config.py"
    assert "abcdefghijklmnopqrstuvwxyz" not in str(scan)


def test_web_and_api_tools_respect_allow_list(client, project) -> None:
    client.put("/api/settings", json={"network_allow_list": ["example.com", "*.trusted.test"]})
    blocked = client.post("/api/tools/web-research", json={"url": "http://127.0.0.1:9/page"})
    assert blocked.status_code == 400 and "allow list" in blocked.json()["detail"]
    blocked_api = client.post("/api/tools/api-test", json={"method": "GET", "url": "http://localhost:9/health"})
    assert blocked_api.status_code == 400
    bad_scheme = client.post("/api/tools/web-research", json={"url": "file:///etc/passwd"})
    assert bad_scheme.status_code == 400
    settings = client.get("/api/settings").json()
    assert settings["network_allow_list"] == ["example.com", "*.trusted.test"]
    client.put("/api/settings", json={"network_allow_list": []})

    from app.tools.web import host_allowed

    assert host_allowed("docs.example.com", ["example.com", "*.trusted.test"])
    assert host_allowed("api.trusted.test", ["example.com", "*.trusted.test"])
    assert not host_allowed("evil.com", ["example.com"])
    assert host_allowed("anything.test", [])


def test_db_test_tool(client, project) -> None:
    root = Path(project["path"])
    connection = sqlite3.connect(root / "app.sqlite")
    connection.execute("CREATE TABLE items (id INTEGER, name TEXT)")
    connection.execute("INSERT INTO items VALUES (1, 'alpha'), (2, 'beta')")
    connection.commit()
    connection.close()

    ok = client.post("/api/tools/db-test", json={"project_id": project["id"], "path": "app.sqlite", "sql": "SELECT name FROM items ORDER BY id"})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["columns"] == ["name"] and body["rows"] == [["alpha"], ["beta"]] and body["row_count"] == 2

    assert client.post("/api/tools/db-test", json={"project_id": project["id"], "path": "app.sqlite", "sql": "DELETE FROM items"}).status_code == 400
    assert client.post("/api/tools/db-test", json={"project_id": project["id"], "path": "missing.sqlite", "sql": "SELECT 1"}).status_code == 404
    assert client.post("/api/tools/db-test", json={"project_id": project["id"], "path": "../outside.sqlite", "sql": "SELECT 1"}).status_code == 400


def test_plugin_create_call_and_delete(client) -> None:
    code = (
        "NAME = 'greeter'\n"
        "DESCRIPTION = 'Says hello'\n"
        "TOOLS = [{'name': 'hello', 'description': 'Greet someone'}]\n"
        "def call(tool, args):\n"
        "    if tool != 'hello':\n"
        "        raise ValueError('unknown tool')\n"
        "    return 'hello ' + str(args.get('who', 'world'))\n"
    )
    created = client.post("/api/plugins", json={"name": "greeter", "code": code})
    assert created.status_code == 200, created.text
    assert created.json()["tools"][0]["name"] == "hello"
    listed = client.get("/api/plugins").json()
    assert any(p["name"] == "greeter" and p["ok"] for p in listed)

    called = client.post("/api/plugins/greeter/call", json={"tool": "hello", "args": {"who": "Ada"}})
    assert called.status_code == 200 and called.json()["result"] == "hello Ada"
    assert client.post("/api/plugins/greeter/call", json={"tool": "nope", "args": {}}).status_code == 400
    assert client.post("/api/plugins", json={"name": "broken", "code": "def call(tool, args):\n    raise RuntimeError('boom')\n" + "x = 1\n" * 3}).status_code == 200
    assert client.post("/api/plugins/broken/call", json={"tool": "x", "args": {}}).status_code == 400
    assert client.delete("/api/plugins/greeter").status_code == 200
    assert client.delete("/api/plugins/greeter").status_code == 404
    client.delete("/api/plugins/broken")
    assert not any(p["name"] == "greeter" for p in client.get("/api/plugins").json())


def test_mcp_server_list_tools_and_call(client, tmp_path: Path) -> None:
    script = tmp_path / "mini_mcp.py"
    script.write_text(
        "import json, sys\n"
        "for line in sys.stdin:\n"
        "    line = line.strip()\n"
        "    if not line:\n"
        "        continue\n"
        "    msg = json.loads(line)\n"
        "    method = msg.get('method')\n"
        "    if method == 'initialize':\n"
        "        print(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': {'protocolVersion': '2024-11-05', 'serverInfo': {'name': 'mini', 'version': '1'}, 'capabilities': {}}}), flush=True)\n"
        "    elif method == 'tools/list':\n"
        "        print(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': {'tools': [{'name': 'echo', 'description': 'Echo text', 'inputSchema': {'type': 'object'}}]}}), flush=True)\n"
        "    elif method == 'tools/call':\n"
        "        params = msg.get('params') or {}\n"
        "        text = params.get('arguments', {}).get('text', '')\n"
        "        print(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': {'content': [{'type': 'text', 'text': 'echo: ' + str(text)}]}}), flush=True)\n",
        "utf-8",
    )
    created = client.post("/api/mcp/servers", json={"name": "mini", "command": sys.executable, "args": [str(script)]})
    assert created.status_code == 200, created.text
    server = created.json()
    assert server["args"] == [str(script)]

    tools = client.post(f"/api/mcp/servers/{server['id']}/tools")
    assert tools.status_code == 200, tools.text
    assert tools.json()["server"]["name"] == "mini"
    assert tools.json()["tools"][0]["name"] == "echo"

    called = client.post(f"/api/mcp/servers/{server['id']}/call", json={"tool": "echo", "arguments": {"text": "hi"}})
    assert called.status_code == 200, called.text
    assert called.json()["text"] == "echo: hi"
    assert called.json()["isError"] is False
    assert client.delete(f"/api/mcp/servers/{server['id']}").status_code == 200

    bad = client.post("/api/mcp/servers", json={"name": "missing", "command": "/nonexistent/command-xyz"})
    assert bad.status_code == 200
    failed = client.post(f"/api/mcp/servers/{bad.json()['id']}/tools")
    assert failed.status_code == 400
    client.delete(f"/api/mcp/servers/{bad.json()['id']}")


def test_eval_suite_run_scores_targets(client) -> None:
    suite = client.post("/api/evals/suites", json={
        "name": "Demo smoke suite",
        "description": "Checks the demo model",
        "cases": [
            {"prompt": "Say something useful", "expect": "demo", "expect_json": False},
            {"prompt": "Return JSON", "expect": "summary", "expect_json": True},
        ],
    })
    assert suite.status_code == 200, suite.text
    suite_id = suite.json()["id"]
    assert suite.json()["case_count"] == 2
    ran = client.post(f"/api/evals/suites/{suite_id}/run", json={"targets": ["fake/demo"]})
    assert ran.status_code == 200, ran.text
    result = ran.json()["results"][0]
    assert result["target"] == "fake/demo" and result["total"] == 2 and result["passed"] == 2
    assert result["pass_rate"] == 100.0
    assert result["tokens"] > 0
    rows = client.get(f"/api/evals/suites/{suite_id}/results").json()
    assert len(rows) == 2 and all(row["passed"] == 1 for row in rows)

    failing = client.post("/api/evals/suites", json={"name": "Fails", "cases": [{"prompt": "Say hi", "expect": "this text is not in the demo output"}]}).json()
    failed = client.post(f"/api/evals/suites/{failing['id']}/run", json={"targets": ["fake/demo"]}).json()["results"][0]
    assert failed["pass_rate"] == 0.0 and failed["cases"][0]["passed"] is False
    assert client.post(f"/api/evals/suites/{suite_id}/run", json={"targets": ["agent:ghost"]}).status_code == 400
    assert client.delete(f"/api/evals/suites/{suite_id}").status_code == 200
    assert suite_id not in [row["id"] for row in client.get("/api/evals/suites").json()]
    assert client.delete(f"/api/evals/suites/{failing['id']}").status_code == 200


@requires_git
def test_schedule_tick_starts_a_run(client, project) -> None:
    created = client.post("/api/schedules", json={
        "project_id": project["id"], "request": "Scheduled demo run", "interval_minutes": 60, "mode": "autonomous",
    })
    assert created.status_code == 200, created.text
    schedule = created.json()
    assert schedule["next_run"] and schedule["mode"] == "autonomous"
    bad = client.post("/api/schedules", json={"project_id": project["id"], "request": "x", "interval_minutes": 60, "mode": "workflow", "workflow_id": "missing"})
    assert bad.status_code == 400

    tick = client.post("/api/schedules/tick", params={"force": 1})
    assert tick.status_code == 200, tick.text
    started = tick.json()["started"]
    assert started, tick.json()
    run = client.get(f"/api/runs/{started[0]}").json()
    assert run["request"] == "Scheduled demo run" and run["mode"] == "autonomous"
    updated = next(row for row in client.get("/api/schedules", params={"project_id": project["id"]}).json() if row["id"] == schedule["id"])
    assert updated["last_run"] and updated["last_status"] == "started"
    notifications = client.get("/api/notifications").json()
    assert any("Scheduled run started" in row["message"] for row in notifications)
    # A second tick while the project has an active run must not start a duplicate.
    if client.get(f"/api/runs/{started[0]}").json()["status"] in ("running", "paused", "needs_approval"):
        again = client.post("/api/schedules/tick", params={"force": 1}).json()
        assert started[0] not in again["started"]
    client.post("/api/runs/stop-all")
    assert client.delete(f"/api/schedules/{schedule['id']}").status_code == 200


@requires_git
def test_git_trigger_and_webhook_receiver(client, project) -> None:
    root = Path(project["path"])
    _git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("v1\n", "utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")

    created = client.post("/api/triggers", json={
        "project_id": project["id"], "branch": "main", "request": "Review new commit {sha}", "mode": "autonomous", "check_minutes": 1,
    })
    assert created.status_code == 200, created.text
    trigger = created.json()
    assert len(trigger["last_sha"]) >= 7
    assert client.post(f"/api/triggers/{trigger['id']}/check").json()["started"] is False

    (root / "README.md").write_text("v2\n", "utf-8")
    _git(root, "commit", "-qam", "second")
    checked = client.post(f"/api/triggers/{trigger['id']}/check").json()
    assert checked["started"] is True and checked["run_id"], checked
    run = client.get(f"/api/runs/{checked['run_id']}").json()
    assert run["request"].startswith("Review new commit ") and run["mode"] == "autonomous"
    client.post("/api/runs/stop-all")
    _wait(client, checked["run_id"], {"stopped", "failed", "done"})

    # Push webhook (GitHub style payload) starts a trigger when the branch head is new.
    (root / "README.md").write_text("v3\n", "utf-8")
    _git(root, "commit", "-qam", "third")
    hook = client.post(f"/api/git/webhook?project_id={project['id']}", json={"ref": "refs/heads/main", "after": "abc123"})
    assert hook.status_code == 200, hook.text
    assert hook.json()["started"], hook.json()
    client.post("/api/runs/stop-all")
    assert client.delete(f"/api/triggers/{trigger['id']}").status_code == 200


def test_webhooks_and_notifications_crud(client) -> None:
    assert client.post("/api/webhooks", json={"url": "ftp://example.com/hook"}).status_code == 400
    created = client.post("/api/webhooks", json={"url": "http://127.0.0.1:9/hook", "events": "run.status,approval.request"})
    assert created.status_code == 200, created.text
    hook = created.json()
    assert any(row["id"] == hook["id"] for row in client.get("/api/webhooks").json())
    assert client.delete(f"/api/webhooks/{hook['id']}").status_code == 200
    assert client.get("/api/notifications").status_code == 200
    assert client.post("/api/notifications/read-all").json()["ok"] is True
    assert client.get("/api/notifications", params={"unread_only": 1}).json() == []


# ------------------------------------------------------------------ accounts, roles, audit
def test_accounts_roles_login_and_audit() -> None:
    home = tempfile.mkdtemp(prefix="devcrew-auth-")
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
        raise AssertionError("Auth test server did not start")
    try:
        with httpx.Client(base_url=base, timeout=20) as anon:
            status = anon.get("/api/auth/status").json()
            assert status["auth_required"] is True and status["has_users"] is False and status["login_required"] is True
            assert anon.get("/api/projects").status_code == 401
            assert anon.post("/api/settings", json={"demo_mode": True}).status_code == 401

        with httpx.Client(base_url=base, timeout=20) as admin:
            setup = admin.post("/api/auth/setup", json={"username": "Admin", "password": "strong-pass-1"})
            assert setup.status_code == 200, setup.text
            assert setup.json()["user"]["username"] == "admin" and setup.json()["user"]["role"] == "admin"
            assert admin.cookies.get("devcrew_session")
            assert admin.get("/api/auth/status").json()["login_required"] is False
            assert admin.post("/api/auth/setup", json={"username": "second", "password": "strong-pass-2"}).status_code == 400
            assert admin.get("/api/projects").status_code == 200
            admin.put("/api/settings", json={"demo_mode": True})

            viewer_create = admin.post("/api/users", json={"username": "viewer1", "password": "viewer-pass-1", "role": "viewer"})
            assert viewer_create.status_code == 200, viewer_create.text
            viewer_id = viewer_create.json()["id"]
            assert admin.post("/api/users", json={"username": "viewer1", "password": "viewer-pass-2"}).status_code == 409
            assert admin.post("/api/users", json={"username": "member1", "password": "member-pass-1", "role": "member"}).status_code == 200

            users = admin.get("/api/users").json()
            assert {row["username"] for row in users} >= {"admin", "viewer1", "member1"}
            assert all("password_hash" not in row for row in users)
            audit = admin.get("/api/audit").json()
            assert any(row["action"] == "POST /api/users" and row["actor"] == "admin" for row in audit)
            assert not any("strong-pass" in str(row) for row in audit)

        with httpx.Client(base_url=base, timeout=20) as viewer:
            login = viewer.post("/api/auth/login", json={"username": "viewer1", "password": "viewer-pass-1"})
            assert login.status_code == 200, login.text
            assert viewer.get("/api/projects").status_code == 200
            assert viewer.get("/api/users").status_code == 403
            assert viewer.post("/api/projects/open", json={"path": "/tmp"}).status_code == 403
            assert viewer.put("/api/settings", json={"theme": "light"}).status_code == 403
            assert viewer.post("/api/auth/logout").status_code == 200
            assert viewer.get("/api/projects").status_code == 401

        with httpx.Client(base_url=base, timeout=20) as member:
            login = member.post("/api/auth/login", json={"username": "member1", "password": "member-pass-1"})
            assert login.status_code == 200, login.text
            # A member may pick a theme, but owner settings (commands, limits) stay with the admin.
            assert member.put("/api/settings", json={"theme": "light"}).status_code == 200
            assert member.put("/api/settings", json={"dev_command": "echo pwned"}).status_code == 403
            assert member.put("/api/settings", json={"test_command": "echo pwned"}).status_code == 403
            assert member.put("/api/settings", json={"allow_signup": False}).status_code == 403
            assert member.get("/api/admin/overview").status_code == 403
            assert member.get("/api/users").status_code == 403

        with httpx.Client(base_url=base, timeout=20) as wrong:
            assert wrong.post("/api/auth/login", json={"username": "admin", "password": "bad-password"}).status_code == 401

        # Bearer tokens (returned by login) work for scripts and the CLI.
        token = httpx.post(f"{base}/api/auth/login", json={"username": "admin", "password": "strong-pass-1"}, timeout=10).json()["token"]
        assert httpx.get(f"{base}/api/projects", headers={"Authorization": f"Bearer {token}"}, timeout=10).status_code == 200

        with httpx.Client(base_url=base, timeout=20) as admin:
            assert admin.post("/api/auth/login", json={"username": "admin", "password": "strong-pass-1"}).status_code == 200
            assert admin.put(f"/api/users/{viewer_id}", json={"role": "admin"}).json()["role"] == "admin"
            assert admin.post("/api/auth/password", json={"current": "wrong", "new": "new-pass-123"}).status_code == 400
            assert admin.post("/api/auth/password", json={"current": "strong-pass-1", "new": "new-pass-123"}).status_code == 200
            assert admin.delete(f"/api/users/{viewer_id}").status_code == 200
    finally:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()


def test_page_route_does_not_serve_files_outside_frontend(client) -> None:
    """Encoded '..' in a page URL must not escape frontend/dist."""
    for path in ("/%2e%2e/package.json", "/%2e%2e/%2e%2e/backend/app/config.py"):
        response = client.get(path)
        assert response.status_code in (200, 404)
        assert "devcrew-frontend" not in response.text
        assert "DEFAULT_SETTINGS" not in response.text
