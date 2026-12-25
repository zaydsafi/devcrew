"""System status and activity feed: read-only facts for the dashboard and the status light."""
from __future__ import annotations

import os
import platform
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from .. import db, secrets, security
from ..config import VERSION, data_dir, db_path, docker_available, home_source
from ..providers import registry

router = APIRouter(prefix="/api", tags=["system"])

_STARTED_AT = time.time()


def _count(table: str, where: str = "", params: tuple[Any, ...] = ()) -> int:
    sql = f"SELECT COUNT(*) AS n FROM {table}" + (f" WHERE {where}" if where else "")
    row = db.query_one(sql, params)
    return int(row["n"]) if row else 0


def _workspace_count() -> int:
    folder = data_dir() / "workspaces"
    if not folder.is_dir():
        return 0
    try:
        return len([item for item in folder.iterdir() if item.is_dir()])
    except OSError:
        return 0


SKIP_FOLDERS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", ".next", "target", ".idea"}


def _count_files(root: Path, limit: int = 20000) -> int:
    """Count normal files in a project folder, with no walk into heavy folders."""
    total = 0
    stack = [root]
    while stack and total < limit:
        folder = stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if entry.name not in SKIP_FOLDERS and not entry.name.startswith("."):
                                stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += 1
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _db_size() -> int:
    total = 0
    base = db_path()
    for suffix in ("", "-wal", "-shm"):
        item = Path(str(base) + suffix)
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


@router.get("/system/info")
def system_info() -> dict[str, Any]:
    """Version, uptime, storage size and counts. No secrets and no project contents."""
    settings = db.get_settings()
    providers = [name for name in registry.PROVIDERS if secrets.get_key(name) or name == "ollama"]
    return {
        "ok": True,
        "name": "DevCrew",
        "version": VERSION,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_STARTED_AT)),
        "uptime_seconds": int(time.time() - _STARTED_AT),
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "data_dir": str(data_dir()),
        "data_dir_source": home_source(),
        "db_size_bytes": _db_size(),
        "counts": {
            "projects": _count("projects"),
            "workspaces": _workspace_count(),
            "runs": _count("runs"),
            "active_runs": _count("runs", "status IN ('running', 'needs_approval', 'paused', 'stopping')"),
            "tasks": _count("tasks"),
            "agents": _count("agents"),
            "users": _count("users"),
            "teams": _count("teams"),
            "pending_approvals": _count("approvals", "status = 'pending'"),
            "unread_notifications": _count("notifications", "read = 0"),
        },
        "providers_ready": providers,
        "demo_mode": bool(settings.get("demo_mode")),
        "provider": settings.get("provider", ""),
        "auth_required": security.auth_required(),
        "docker_available": docker_available(),
        "require_command_approval": settings.get("require_command_approval"),
    }


@router.get("/system/project-stats")
def project_stats(project_id: str = Query(..., min_length=1, max_length=80)) -> dict[str, Any]:
    """Files, tasks, the last run and the last test result for one project."""
    project = db.query_one("SELECT id, name, path FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    root = Path(project["path"])

    task_rows = db.query(
        "SELECT t.status, COUNT(*) AS n FROM tasks t JOIN runs r ON r.id = t.run_id "
        "WHERE r.project_id = ? GROUP BY t.status",
        (project_id,),
    )
    by_status = {row["status"]: int(row["n"]) for row in task_rows}
    tasks_total = sum(by_status.values())

    last_run = db.query_one(
        "SELECT id, request, status, error, created_at, updated_at FROM runs "
        "WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
        (project_id,),
    )
    last_test = db.query_one(
        "SELECT tr.id, tr.run_id, tr.task_id, tr.command, tr.passed, tr.output, tr.created_at "
        "FROM test_results tr JOIN runs r ON r.id = tr.run_id "
        "WHERE r.project_id = ? ORDER BY tr.created_at DESC LIMIT 1",
        (project_id,),
    )

    return {
        "project_id": project["id"],
        "name": project["name"],
        "path": project["path"],
        "files": _count_files(root) if root.is_dir() else 0,
        "tasks": {
            "total": tasks_total,
            "done": by_status.get("done", 0),
            "failed": by_status.get("failed", 0),
            "open": tasks_total - by_status.get("done", 0) - by_status.get("failed", 0),
        },
        "last_run": (
            {
                "id": last_run["id"], "request": last_run["request"], "status": last_run["status"],
                "error": last_run["error"], "created_at": last_run["created_at"],
                "updated_at": last_run["updated_at"],
            }
            if last_run else None
        ),
        "last_test": (
            {
                "id": last_test["id"], "run_id": last_test["run_id"], "task_id": last_test["task_id"],
                "command": last_test["command"], "passed": bool(last_test["passed"]),
                "output_tail": (last_test["output"] or "")[-400:], "created_at": last_test["created_at"],
            }
            if last_test else None
        ),
    }


@router.get("/system/activity")
def system_activity(
    project_id: str = Query("", max_length=80),
    limit: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    """Newest events from runs, approvals and notifications, as one feed."""
    items: list[dict[str, Any]] = []

    run_sql = "SELECT id, project_id, request, status, error, created_at, updated_at FROM runs"
    run_params: tuple[Any, ...] = ()
    if project_id:
        run_sql += " WHERE project_id = ?"
        run_params = (project_id,)
    run_sql += " ORDER BY created_at DESC LIMIT ?"
    for run in db.query(run_sql, (*run_params, limit)):
        title = (run["request"] or "Untitled run").strip()
        items.append({
            "id": f"run-start-{run['id']}", "kind": "run", "status": run["status"],
            "title": title[:160], "detail": f"Run {run['status'].replace('_', ' ')}",
            "project_id": run["project_id"], "run_id": run["id"], "created_at": run["created_at"],
        })
        if run["status"] in ("done", "failed", "stopped") and run["updated_at"]:
            items.append({
                "id": f"run-end-{run['id']}", "kind": "run", "status": run["status"],
                "title": title[:160], "detail": (run["error"] or f"Run finished: {run['status']}")[:240],
                "project_id": run["project_id"], "run_id": run["id"], "created_at": run["updated_at"],
            })

    approval_sql = (
        "SELECT a.id, a.kind, a.status, a.created_at, r.project_id FROM approvals a "
        "LEFT JOIN runs r ON r.id = a.run_id"
    )
    approval_params: tuple[Any, ...] = ()
    if project_id:
        approval_sql += " WHERE r.project_id = ?"
        approval_params = (project_id,)
    approval_sql += " ORDER BY a.created_at DESC LIMIT ?"
    for row in db.query(approval_sql, (*approval_params, limit)):
        items.append({
            "id": f"approval-{row['id']}", "kind": "approval", "status": row["status"],
            "title": f"Approval: {row['kind']}", "detail": f"Status: {row['status']}",
            "project_id": row["project_id"] or "", "created_at": row["created_at"],
        })

    note_sql = "SELECT id, project_id, level, message, created_at FROM notifications"
    note_params: tuple[Any, ...] = ()
    if project_id:
        note_sql += " WHERE project_id = ? OR project_id = ''"
        note_params = (project_id,)
    note_sql += " ORDER BY created_at DESC LIMIT ?"
    for row in db.query(note_sql, (*note_params, limit)):
        items.append({
            "id": f"note-{row['id']}", "kind": "notification", "status": row["level"],
            "title": row["message"][:160], "detail": "Notification",
            "project_id": row["project_id"] or "", "created_at": row["created_at"],
        })

    items.sort(key=lambda item: item["created_at"], reverse=True)
    return {"items": items[:limit]}
