"""App integrations: per-account settings, a real message, clear errors and run messages."""
from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _Receiver(BaseHTTPRequestHandler):
    posts: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        if "slow" in self.path:
            time.sleep(8)  # a stuck app
        length = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        try:
            body = json.loads(raw or "{}")
        except Exception:
            body = {"raw": raw}
        _Receiver.posts.append({"path": self.path, "body": body})
        payload = b'{"ok": true}'
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args) -> None:  # quiet
        pass


@pytest.fixture()
def receiver():
    _Receiver.posts = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Receiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/hook"
    finally:
        server.shutdown()
        server.server_close()


def test_catalog_lists_popular_apps(client) -> None:
    body = client.get("/api/integrations").json()
    names = {app["name"] for app in body["apps"]}
    assert {"slack", "discord", "telegram", "github", "notion", "webhook"} <= names
    assert all("fields" in app and "connected" in app for app in body["apps"])
    assert body["apps"][0]["connected"] is False or isinstance(body["apps"][0]["connected"], bool)


def test_settings_are_private_and_masked(client, receiver) -> None:
    saved = client.put("/api/integrations/slack", json={"webhook_url": receiver})
    assert saved.status_code == 200, saved.text
    assert saved.json()["connected"] is True
    assert receiver not in saved.text  # a secret is never sent back whole

    listing = client.get("/api/integrations").json()
    slack = next(app for app in listing["apps"] if app["name"] == "slack")
    assert slack["connected"] is True
    assert slack["fields"][0]["has_value"] is True
    assert slack["fields"][0]["value"] != receiver

    assert client.delete("/api/integrations/slack").status_code == 200
    after = next(app for app in client.get("/api/integrations").json()["apps"] if app["name"] == "slack")
    assert after["connected"] is False


def test_message_reaches_a_real_receiver(client, receiver) -> None:
    assert client.put("/api/integrations/webhook", json={"url": receiver}).status_code == 200

    sent = client.post("/api/integrations/webhook/message", json={"text": "Deploy is ready"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["ok"] is True, sent.json()
    assert _Receiver.posts, "the receiver got no request"
    body = _Receiver.posts[-1]["body"]
    assert body["text"] == "Deploy is ready"
    assert body["event"] == "integration.message"

    tested = client.post("/api/integrations/webhook/test")
    assert tested.status_code == 200
    assert tested.json()["ok"] is True, tested.json()
    client.delete("/api/integrations/webhook")


def test_missing_connection_and_unknown_app_give_clear_errors(client) -> None:
    assert client.put("/api/integrations/nope", json={}).status_code == 404
    assert client.post("/api/integrations/slack/message", json={"text": "hi"}).status_code == 400
    assert client.post("/api/integrations/slack/test").status_code == 400
    assert client.put("/api/integrations/slack", json={}).status_code == 400  # required field missing


def test_a_dead_webhook_reports_the_failure(client) -> None:
    assert client.put("/api/integrations/webhook", json={"url": "http://127.0.0.1:1/hook"}).status_code == 200
    result = client.post("/api/integrations/webhook/test")
    assert result.status_code == 200
    assert result.json()["ok"] is False
    assert result.json()["detail"]
    client.delete("/api/integrations/webhook")


def test_a_slow_app_does_not_hold_up_the_run() -> None:
    """Two apps are called together, and one stuck app stops after the short timeout."""
    from app import db, integrations

    db.init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        _Receiver.posts = []
        integrations.save("slow-user", "slack", {"webhook_url": f"http://127.0.0.1:{port}/slow"})
        integrations.save("slow-user", "webhook", {"url": f"http://127.0.0.1:{port}/fast"})

        started = time.monotonic()
        results = asyncio.run(integrations.notify_run_async("slow-user", "Hi", "Add a check", "done", "abcdef123456"))
        elapsed = time.monotonic() - started

        # Two calls at the same time; the stuck one gives up after a few seconds.
        assert elapsed < 7, f"the run waited {elapsed:.1f}s for the stuck app"
        assert {item["app"] for item in results} == {"slack", "webhook"}
        assert next(item for item in results if item["app"] == "webhook")["ok"] is True
        assert next(item for item in results if item["app"] == "slack")["ok"] is False
        assert any(post["path"] == "/fast" for post in _Receiver.posts)
    finally:
        integrations.delete("slow-user", "slack")
        integrations.delete("slow-user", "webhook")
        server.shutdown()
        server.server_close()


def test_a_failed_app_message_logs_one_warning(tmp_path) -> None:
    """A dead app writes one short warning line to the run log, not a silent drop."""
    from app import db, integrations
    from app.orchestrator import engine

    db.init_db()
    folder = tmp_path / "warn-project"
    folder.mkdir()
    project_id = db.new_id()
    stamp = db.now()
    db.insert("projects", {
        "id": project_id, "name": "warn-project", "path": str(folder),
        "team_id": "default", "created_at": stamp, "last_opened_at": stamp, "archived": 0,
    })
    run_id = db.new_id()
    db.insert("runs", {
        "id": run_id, "project_id": project_id, "request": "Add a health note",
        "mode": "act", "status": "done", "stage": "finish", "state": "{}", "error": "",
        "tokens": 0, "cost": 0.0, "created_at": stamp, "updated_at": stamp,
        "workflow_id": "", "user_id": "warn-user",
    })

    # A port that nothing listens on: the send fails at once.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
    integrations.save("warn-user", "webhook", {"url": f"http://127.0.0.1:{closed_port}/dead"})

    async def fire() -> None:
        await engine.RunEngine(run_id)._notify_apps("done")
        # The send runs in the background; wait for it before reading the log.
        await asyncio.gather(*list(engine._background))

    try:
        asyncio.run(fire())
    finally:
        integrations.delete("warn-user", "webhook")

    lines: list[str] = []
    for row in db.query("SELECT type, payload FROM events WHERE run_id = ? ORDER BY id", (run_id,)):
        if row["type"] != "log":
            continue
        payload = row["payload"]
        data = json.loads(payload) if isinstance(payload, str) else (payload or {})
        lines.append(str(data.get("message") or ""))

    warnings = [line for line in lines if line.startswith("App message failed for")]
    assert len(warnings) == 1, lines
    assert warnings[0].startswith("App message failed for webhook:"), warnings
    assert not [line for line in lines if line.startswith("App messages skipped")]


def test_run_message_goes_to_connected_chat_apps(tmp_path) -> None:
    """The run result is sent to chat apps only, and only when the user turned it on."""
    from app import db, integrations

    db.init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/hook"
    try:
        _Receiver.posts = []
        integrations.save("run-user", "webhook", {"url": url})
        results = integrations.notify_run("run-user", "Hi", "Add a health check", "done", "abcdef123456")
        assert results and results[0]["ok"] is True
        assert _Receiver.posts, "no run message arrived"
        assert "finished and merged" in _Receiver.posts[-1]["body"]["text"]
        assert "Add a health check" in _Receiver.posts[-1]["body"]["text"]

        # Off means no message.
        integrations.save("run-user", "webhook", {"notify_runs": False})
        _Receiver.posts = []
        integrations.notify_run("run-user", "Hi", "Add a health check", "done", "abcdef123456")
        assert _Receiver.posts == []
    finally:
        integrations.delete("run-user", "webhook")
        server.shutdown()
        server.server_close()
