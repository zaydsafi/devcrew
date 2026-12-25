"""SQLite connection, migrations and helpers. Plain SQL, no ORM."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any, Iterable

from .config import db_path

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

MIGRATIONS: list[str] = [
    """
    CREATE TABLE projects (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        path TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        last_opened_at TEXT NOT NULL
    );
    CREATE TABLE agents (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        role TEXT NOT NULL,
        system_prompt TEXT NOT NULL,
        model TEXT DEFAULT '',
        fallback_model TEXT DEFAULT '',
        tools TEXT DEFAULT '[]',
        permissions TEXT DEFAULT '{}',
        limits TEXT DEFAULT '{}',
        builtin INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE conversations (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        meta TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    );
    CREATE TABLE runs (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        request TEXT NOT NULL,
        mode TEXT NOT NULL DEFAULT 'act',
        status TEXT NOT NULL,
        stage TEXT NOT NULL DEFAULT 'start',
        state TEXT DEFAULT '{}',
        error TEXT DEFAULT '',
        tokens INTEGER DEFAULT 0,
        cost REAL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE tasks (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        agent_id TEXT NOT NULL,
        status TEXT NOT NULL,
        depends_on TEXT DEFAULT '[]',
        attempts INTEGER DEFAULT 0,
        result TEXT DEFAULT '',
        logs TEXT DEFAULT '',
        files_changed TEXT DEFAULT '[]',
        order_index INTEGER DEFAULT 0,
        tokens INTEGER DEFAULT 0,
        cost REAL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE approvals (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        task_id TEXT,
        kind TEXT NOT NULL,
        payload TEXT DEFAULT '{}',
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        decided_at TEXT
    );
    CREATE TABLE tool_calls (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        task_id TEXT,
        tool TEXT NOT NULL,
        arguments TEXT DEFAULT '{}',
        result TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE file_changes (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        task_id TEXT,
        path TEXT NOT NULL,
        diff TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE test_results (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        task_id TEXT,
        command TEXT NOT NULL,
        passed INTEGER NOT NULL,
        output TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        type TEXT NOT NULL,
        payload TEXT DEFAULT '{}',
        created_at TEXT NOT NULL
    );
    CREATE TABLE memories (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        kind TEXT NOT NULL DEFAULT 'note',
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE providers (
        name TEXT PRIMARY KEY,
        label TEXT NOT NULL,
        base_url TEXT DEFAULT '',
        default_model TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE usage (
        id TEXT PRIMARY KEY,
        run_id TEXT,
        task_id TEXT,
        agent_id TEXT,
        model TEXT NOT NULL,
        prompt_tokens INTEGER DEFAULT 0,
        completion_tokens INTEGER DEFAULT 0,
        cost REAL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
    # 002: team features - workflows, agent messages, prompts, knowledge documents, scheduled tasks
    """
    ALTER TABLE runs ADD COLUMN workflow_id TEXT DEFAULT '';
    ALTER TABLE agents ADD COLUMN output TEXT DEFAULT 'text';
    CREATE TABLE workflows (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        graph TEXT DEFAULT '{}',
        builtin INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE agent_messages (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        run_id TEXT DEFAULT '',
        from_agent TEXT NOT NULL,
        to_agent TEXT NOT NULL DEFAULT '*',
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE prompts (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        body TEXT NOT NULL,
        tags TEXT DEFAULT '',
        builtin INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE documents (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        name TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE scheduled_tasks (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        request TEXT NOT NULL,
        interval_minutes INTEGER NOT NULL,
        enabled INTEGER DEFAULT 1,
        last_run TEXT,
        next_run TEXT,
        created_at TEXT NOT NULL
    );
    """,
    # 003: users, access, audit, MCP, plugins, triggers, evals, webhooks, notifications
    """
    CREATE TABLE users (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member',
        created_at TEXT NOT NULL
    );
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    );
    CREATE TABLE audit_log (
        id TEXT PRIMARY KEY,
        actor TEXT NOT NULL DEFAULT '',
        action TEXT NOT NULL,
        target TEXT DEFAULT '',
        status INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE mcp_servers (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        command TEXT NOT NULL,
        args TEXT DEFAULT '[]',
        env TEXT DEFAULT '{}',
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE plugins (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE git_triggers (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        branch TEXT NOT NULL,
        request TEXT NOT NULL,
        mode TEXT DEFAULT 'act',
        workflow_id TEXT DEFAULT '',
        enabled INTEGER DEFAULT 1,
        last_sha TEXT DEFAULT '',
        check_minutes INTEGER DEFAULT 5,
        last_check TEXT,
        last_error TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE eval_suites (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        cases TEXT DEFAULT '[]',
        created_at TEXT NOT NULL
    );
    CREATE TABLE eval_results (
        id TEXT PRIMARY KEY,
        suite_id TEXT NOT NULL,
        target TEXT NOT NULL,
        case_index INTEGER NOT NULL,
        passed INTEGER NOT NULL,
        score REAL DEFAULT 0,
        output TEXT DEFAULT '',
        seconds REAL DEFAULT 0,
        tokens INTEGER DEFAULT 0,
        cost REAL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE webhooks (
        id TEXT PRIMARY KEY,
        url TEXT NOT NULL,
        events TEXT DEFAULT '*',
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE notifications (
        id TEXT PRIMARY KEY,
        project_id TEXT DEFAULT '',
        level TEXT DEFAULT 'info',
        message TEXT NOT NULL,
        read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );
    ALTER TABLE scheduled_tasks ADD COLUMN mode TEXT DEFAULT 'act';
    ALTER TABLE scheduled_tasks ADD COLUMN workflow_id TEXT DEFAULT '';
    ALTER TABLE scheduled_tasks ADD COLUMN last_error TEXT DEFAULT '';
    ALTER TABLE scheduled_tasks ADD COLUMN last_status TEXT DEFAULT '';
    """,
    # 004: teams - projects and user accounts belong to a team
    """
    CREATE TABLE teams (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    ALTER TABLE users ADD COLUMN team_id TEXT DEFAULT '';
    ALTER TABLE projects ADD COLUMN team_id TEXT DEFAULT '';
    """,
    # 005: SaaS - each team has a plan, an account can be disabled
    """
    ALTER TABLE teams ADD COLUMN plan TEXT DEFAULT 'free';
    ALTER TABLE users ADD COLUMN disabled INTEGER DEFAULT 0;
    UPDATE teams SET plan = 'unlimited' WHERE id = 'default';
    """,
    # 006: SaaS extras - trial period, team API keys, invites, session details
    """
    ALTER TABLE teams ADD COLUMN trial_ends_at TEXT DEFAULT '';
    CREATE TABLE api_keys (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        team_id TEXT NOT NULL DEFAULT '',
        name TEXT NOT NULL,
        prefix TEXT NOT NULL,
        key_hash TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        last_used_at TEXT DEFAULT ''
    );
    CREATE TABLE invites (
        id TEXT PRIMARY KEY,
        team_id TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member',
        token_hash TEXT NOT NULL UNIQUE,
        prefix TEXT NOT NULL,
        created_by TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        used_at TEXT DEFAULT '',
        used_by TEXT DEFAULT ''
    );
    ALTER TABLE sessions ADD COLUMN user_agent TEXT DEFAULT '';
    ALTER TABLE sessions ADD COLUMN ip TEXT DEFAULT '';
    """,
    # 007: an agent can be switched off without deleting it
    """
    ALTER TABLE agents ADD COLUMN enabled INTEGER DEFAULT 1;
    """,
    # 008: a project can be put away without deleting its folder
    """
    ALTER TABLE projects ADD COLUMN archived INTEGER DEFAULT 0;
    """,
    # 009: private account devices, live server choices, advanced schedules
    """
    CREATE TABLE devices (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        name TEXT NOT NULL,
        kind TEXT DEFAULT 'phone',
        token_hash TEXT NOT NULL UNIQUE,
        allowed INTEGER DEFAULT 0,
        last_seen TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE device_commands (
        id TEXT PRIMARY KEY,
        device_id TEXT NOT NULL,
        action TEXT NOT NULL,
        args TEXT DEFAULT '{}',
        status TEXT DEFAULT 'queued',
        result TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        delivered_at TEXT DEFAULT ''
    );
    ALTER TABLE projects ADD COLUMN dev_command TEXT DEFAULT '';
    ALTER TABLE projects ADD COLUMN live_port INTEGER DEFAULT 0;
    ALTER TABLE scheduled_tasks ADD COLUMN at_time TEXT DEFAULT '';
    ALTER TABLE scheduled_tasks ADD COLUMN max_retries INTEGER DEFAULT 0;
    ALTER TABLE scheduled_tasks ADD COLUMN retry_count INTEGER DEFAULT 0;
    ALTER TABLE scheduled_tasks ADD COLUMN last_run_id TEXT DEFAULT '';
    ALTER TABLE scheduled_tasks ADD COLUMN then_request TEXT DEFAULT '';
    """,
    # 010: a run knows its account, so a run can use that account's allowed devices
    """
    ALTER TABLE runs ADD COLUMN user_id TEXT DEFAULT '';
    ALTER TABLE device_commands ADD COLUMN run_id TEXT DEFAULT '';
    """,
]


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def new_id() -> str:
    return uuid.uuid4().hex


def connect() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(str(db_path()), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA foreign_keys=ON")
    return _conn


def reset() -> None:
    """Close and forget the connection. Used by tests and by backup restore."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None


def init_db() -> None:
    from .agents import specs

    with _lock:
        conn = connect()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        applied = {row["version"] for row in conn.execute("SELECT version FROM schema_version")}
        for version, sql in enumerate(MIGRATIONS, start=1):
            if version not in applied:
                conn.executescript(sql)
                conn.execute(
                    "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (version, now()),
                )
        for agent in specs.BUILTIN_AGENTS:
            conn.execute(
                """INSERT OR IGNORE INTO agents
                (id, name, role, system_prompt, model, fallback_model, tools, permissions, limits, output, builtin, created_at)
                VALUES (?, ?, ?, ?, '', '', ?, ?, ?, ?, 1, ?)""",
                (
                    agent["id"], agent["name"], agent["role"], agent["system_prompt"],
                    json.dumps(agent["tools"]), json.dumps(agent["permissions"]),
                    json.dumps(agent["limits"]), agent.get("output", "text"), now(),
                ),
            )
        for agent in specs.BUILTIN_AGENTS:
            conn.execute("UPDATE agents SET output = ? WHERE id = ? AND builtin = 1", (agent.get("output", "text"), agent["id"]))
        from .orchestrator import templates

        for workflow in templates.BUILTIN_WORKFLOWS:
            conn.execute(
                "INSERT OR IGNORE INTO workflows (id, name, description, graph, builtin, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
                (workflow["id"], workflow["name"], workflow["description"], json.dumps(workflow["graph"]), now(), now()),
            )
        for prompt in templates.BUILTIN_PROMPTS:
            conn.execute(
                "INSERT OR IGNORE INTO prompts (id, title, body, tags, builtin, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                (prompt["id"], prompt["title"], prompt["body"], prompt["tags"], now()),
            )
        # Always keep one default team so every project and account has a team.
        conn.execute(
            "INSERT OR IGNORE INTO teams (id, name, plan, created_at) VALUES ('default', 'My team', 'unlimited', ?)",
            (now(),),
        )
        conn.commit()


def execute(sql: str, params: Iterable[Any] = ()) -> None:
    with _lock:
        conn = connect()
        conn.execute(sql, tuple(params))
        conn.commit()


def query(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with _lock:
        conn = connect()
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]


def query_one(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def insert(table: str, values: dict[str, Any]) -> dict[str, Any]:
    columns = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", values.values())
    return values


def update(table: str, row_id: str, values: dict[str, Any], key: str = "id") -> None:
    if not values:
        return
    sets = ", ".join(f"{column} = ?" for column in values)
    execute(f"UPDATE {table} SET {sets} WHERE {key} = ?", [*values.values(), row_id])


def audit(actor: str, action: str, target: str = "", status: int = 0) -> None:
    """Write one line to the audit log. Never put secrets or request bodies here."""
    try:
        insert("audit_log", {
            "id": new_id(), "actor": (actor or "unknown")[:80], "action": action[:120],
            "target": target[:300], "status": int(status), "created_at": now(),
        })
    except Exception:
        pass


def get_settings() -> dict[str, Any]:
    from .config import DEFAULT_SETTINGS

    stored = {row["key"]: json.loads(row["value"]) for row in query("SELECT key, value FROM settings")}
    merged = dict(DEFAULT_SETTINGS)
    merged.update(stored)
    if merged.get("require_command_approval") is None:
        from .config import docker_available

        merged["require_command_approval"] = not docker_available()
    return merged


def set_settings(values: dict[str, Any]) -> dict[str, Any]:
    for key, value in values.items():
        execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )
    return get_settings()
