"""Unit tests: path safety, database, providers, JSON parsing, fake model."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from app import db
from app.agents import specs
from app.orchestrator import fake
from app.orchestrator.parse import extract_json
from app.providers import registry
from app.tools import paths


def test_safe_path_blocks_escape(tmp_path: Path) -> None:
    with pytest.raises(paths.OutsideProjectError):
        paths.safe_path(tmp_path, "../outside.txt")
    with pytest.raises(paths.OutsideProjectError):
        paths.write_text(tmp_path, "sub/../../outside.txt", "x")
    assert not (tmp_path.parent / "outside.txt").exists()


def test_safe_path_allows_inside(tmp_path: Path) -> None:
    target = paths.write_text(tmp_path, "src/app.py", "print('hi')")
    assert target == (tmp_path / "src" / "app.py").resolve()
    assert paths.read_text(tmp_path, "src/app.py") == "print('hi')"
    with pytest.raises(paths.OutsideProjectError):
        paths.safe_path(tmp_path, "/etc/passwd")  # absolute paths outside the project are rejected


def test_test_detection_needs_real_test_files(tmp_path: Path) -> None:
    from app.tools import shell

    (tmp_path / "tests").mkdir()
    assert shell.detect_test_command(str(tmp_path)) is None
    (tmp_path / "tests" / "test_example.py").write_text("def test_one():\n    assert 1\n", "utf-8")
    command = shell.detect_test_command(str(tmp_path))
    assert command is not None and "pytest" in command
    # pytest exit code 5 means the runner found no tests; that must not count as a failure.
    assert shell.no_tests_collected({"code": 5, "output": "no tests ran in 0.00s"}) is True
    assert shell.no_tests_collected({"code": 1, "output": "1 failed"}) is False
    assert shell.no_tests_collected({"code": 0, "output": "1 passed"}) is False


def test_session_context_lists_earlier_chat_and_runs() -> None:
    """The chat prompt gets earlier messages and runs, so the agent can answer about the past."""
    from app.routers.providers import _session_context

    db.init_db()
    project_id, conversation_id, run_id, task_id = db.new_id(), db.new_id(), db.new_id(), db.new_id()
    stamp = db.now()
    db.insert("conversations", {"id": conversation_id, "project_id": project_id, "title": "older chat", "created_at": stamp})
    db.insert("messages", {
        "id": db.new_id(), "conversation_id": conversation_id, "role": "user",
        "content": "What happened to my project that you failed it", "meta": "{}", "created_at": stamp,
    })
    db.insert("runs", {
        "id": run_id, "project_id": project_id, "request": "Build a notes API", "mode": "autonomous",
        "status": "failed", "stage": "coding", "state": "{}", "error": "Task tests failed: no tests ran",
        "tokens": 0, "cost": 0.0, "created_at": stamp, "updated_at": stamp,
    })
    db.insert("tasks", {
        "id": task_id, "run_id": run_id, "title": "Build the backend part", "description": "",
        "agent_id": "coder-backend", "status": "failed", "depends_on": "[]", "attempts": 1,
        "result": "tests failed", "logs": "", "files_changed": "[]", "order_index": 0,
        "tokens": 0, "cost": 0.0, "created_at": stamp, "updated_at": stamp,
    })
    db.insert("test_results", {
        "id": db.new_id(), "run_id": run_id, "task_id": task_id, "command": "python -m pytest -q",
        "passed": 0, "output": "no tests ran in 0.00s", "created_at": stamp,
    })

    text = _session_context(project_id, conversation_id)
    assert "What happened to my project that you failed it" in text
    assert "Build a notes API" in text
    assert "Task tests failed: no tests ran" in text
    assert "Build the backend part" in text
    assert "no tests ran in 0.00s" in text


def test_migrations_are_idempotent() -> None:
    db.init_db()
    db.init_db()
    rows = db.query("SELECT version FROM schema_version ORDER BY version")
    assert [row["version"] for row in rows] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    tables = {row["name"] for row in db.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
    for name in ("projects", "runs", "tasks", "agents", "approvals", "usage", "memories", "settings"):
        assert name in tables


def test_builtin_agents_seeded(client) -> None:
    agents = client.get("/api/agents").json()
    assert {a["id"] for a in agents} >= set(specs.BY_ID)
    for agent in agents:
        assert agent["role"] and agent["system_prompt"]
        assert isinstance(agent["tools"], list)


def test_agent_contracts_have_required_fields() -> None:
    for agent in specs.BUILTIN_AGENTS:
        assert agent["name"] and agent["role"] and agent["system_prompt"]
        assert agent["output"] in ("text", "plan", "files", "docs")
        assert "can_write_files" in agent["permissions"]


def test_model_names_are_qualified_and_free_marked() -> None:
    assert registry.qualify_model("openrouter", "meta/llama:free") == "openrouter/meta/llama:free"
    assert registry.qualify_model("ollama", "llama3.1") == "ollama/llama3.1"
    assert registry.qualify_model("custom", "my-model") == "custom/my-model"
    assert registry.qualify_model("openrouter", "openrouter/already/qualified") == "openrouter/already/qualified"
    assert registry.is_free("openrouter/meta/llama:free")
    assert registry.is_free("ollama/llama3.1")
    assert not registry.is_free("openai/gpt-4o")
    with pytest.raises(KeyError):
        registry.get("unknown-provider")


def test_keys_never_reach_the_database(client) -> None:
    client.put("/api/providers/openrouter/key", json={"key": "sk-or-test-secret-12345"})
    providers = client.get("/api/providers").json()["providers"]
    openrouter = next(p for p in providers if p["name"] == "openrouter")
    assert openrouter["has_key"] is True
    assert "secret" not in openrouter["key_hint"]
    dump = str(client.get("/api/backup/export").json())
    assert "sk-or-test-secret" not in dump
    settings = str(client.get("/api/settings").json())
    assert "sk-or-test-secret" not in settings
    pe = next(p for p in providers if p["name"] == "openrouter")
    assert pe["key_hint"].startswith("sk-o")


def test_extract_json_handles_fences_and_noise() -> None:
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"tasks": []} thanks') == {"tasks": []}
    assert extract_json("not json at all") is None
    assert extract_json("") is None


def test_fake_model_outputs_shape() -> None:
    plan = extract_json(fake.output("plan", "build a todo app"))
    assert plan and len(plan["tasks"]) >= 2
    code = extract_json(fake.output("code", "x", title="Add feature"))
    assert code["files"][0]["path"].startswith("devcrew_demo/")
    review = fake.output("review", "x")
    assert "BLOCKING:" not in review


def test_settings_validation(client) -> None:
    assert client.put("/api/settings", json={"nope": 1}).status_code == 400
    assert client.put("/api/settings", json={"provider": "not-a-provider"}).status_code == 400
    response = client.put("/api/settings", json={"max_parallel_agents": 99, "run_cost_limit_usd": -5})
    assert response.status_code == 200
    body = response.json()
    assert body["max_parallel_agents"] == 10
    assert body["run_cost_limit_usd"] == 0.0
    assert body["demo_mode"] is True


def test_new_run_uses_the_project_branch(tmp_path) -> None:
    """A folder left on a devcrew run branch must start the next run from main."""
    import asyncio
    import subprocess

    from app.tools import git

    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "readme.md").write_text("hello\n", "utf-8")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

    def sh(*args: str) -> None:
        subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, env={**__import__("os").environ, **env})

    sh("init", "-q", "-b", "main")
    sh("add", "-A")
    sh("commit", "-q", "-m", "first")
    sh("checkout", "-q", "-b", "devcrew/run-abcdef12")

    assert asyncio.run(git.base_branch(str(folder))) == "main"
    assert asyncio.run(git.current_branch(str(folder))) == "main"


def test_provider_errors_get_a_short_clear_message() -> None:
    """The raw provider text stays short, and a 404 tells the user what to fix."""
    from app.providers import llm

    class NotFound(Exception):
        status_code = 404

    class Auth(Exception):
        status_code = 401

    class Rate(Exception):
        status_code = 429

    message, retry = llm.friendly_error(
        NotFound('NotFoundError: OpenrouterException - Provider returned error - {"status":404,"title":"Not Found",'
                 '"detail":"Function 8c5526a6-7ce6-4d65-b5d6-62c72144cf15: Not found for account"}'),
        "openrouter/some/model",
    )
    assert retry is False
    assert "404" in message and "model" in message and "openrouter/some/model" in message
    assert len(message) < 320

    refused, retry_refused = llm.friendly_error(Auth("invalid api key"), "openrouter/x")
    assert retry_refused is False and "API key" in refused

    busy, retry_busy = llm.friendly_error(Rate("rate limit exceeded"), "openrouter/x")
    assert retry_busy is True and "429" in busy

    # A plain error with no status gives a short generic line.
    other, _ = llm.friendly_error(RuntimeError("x" * 600), "openrouter/x")
    assert len(other) < 320

    # OpenRouter answers 400 for a model id that does not exist.
    class BadModel(Exception):
        status_code = 400

    wrong, retry_wrong = llm.friendly_error(
        BadModel("litellm.BadRequestError: OpenrouterException - no-such-model-xyz is not a valid model ID"),
        "openrouter/no-such-model-xyz",
    )
    assert retry_wrong is False and "model name" in wrong and "openrouter/no-such-model-xyz" in wrong


def test_a_public_model_list_does_not_prove_the_key() -> None:
    """OpenRouter lists models without a key, so a bad key must fail the Test button."""
    import asyncio

    import httpx

    from app.providers import llm

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/key"):
            return httpx.Response(401, json={"error": {"message": "No auth credentials found"}})
        return httpx.Response(200, json={"data": [{"id": "free/model"}]})

    async def run() -> str:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            try:
                await llm._check_key(client, "openrouter", "https://openrouter.ai/api/v1", "bad-key")
            except llm.ProviderError as exc:
                return str(exc)
        return ""

    message = asyncio.run(run())
    assert "API key" in message and "401" in message


def test_one_data_folder_for_the_web_and_desktop_app(monkeypatch, tmp_path) -> None:
    """The web app and the desktop app must resolve the same folder on every OS."""
    from pathlib import Path

    from app import config

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.delenv("DEVCREW_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)

    # A fresh install uses the per-user app data folder of the platform.
    folder, source = config.default_home()
    if config.sys.platform.startswith("win"):
        assert folder.name == "DevCrew" and source == "Windows app data"
    elif config.sys.platform == "darwin":
        assert "Application Support" in str(folder) and source == "macOS app data"
    else:
        assert folder == fake_home / ".local" / "share" / "devcrew" and source == "XDG data home"

    # An older install keeps its data in ~/.devcrew.
    legacy = fake_home / ".devcrew"
    legacy.mkdir()
    (legacy / "devcrew.sqlite3").write_bytes(b"")
    assert config.default_home() == (legacy, "existing ~/.devcrew")

    # An explicit DEVCREW_HOME always wins, for both apps.
    monkeypatch.setenv("DEVCREW_HOME", str(tmp_path / "shared"))
    assert config.default_home() == (tmp_path / "shared", "DEVCREW_HOME")
    assert config.data_dir() == tmp_path / "shared"


def test_offline_mode_refuses_a_cloud_model(tmp_path, monkeypatch) -> None:
    """With offline mode on, a cloud model is refused before any network call."""
    import asyncio

    monkeypatch.setenv("DEVCREW_HOME", str(tmp_path))
    from app import userdata
    from app.providers import llm

    assert llm.is_local_url("http://127.0.0.1:11434") is True
    assert llm.is_local_url("http://localhost:1234/v1") is True
    assert llm.is_local_url("https://openrouter.ai/api/v1") is False

    userdata.set_current_user("offline-user")
    try:
        userdata.set_offline_mode("offline-user", True)
        with __import__("pytest").raises(llm.ProviderError) as caught:
            asyncio.run(llm.complete("openrouter/model", [{"role": "user", "content": "hi"}], retries=0))
        assert "Offline mode is on" in str(caught.value)
    finally:
        userdata.set_offline_mode("offline-user", False)
        userdata.set_current_user("")
