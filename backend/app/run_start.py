"""Create and start a run. Shared by the HTTP API, schedules and Git triggers."""
from __future__ import annotations

import json

from fastapi import HTTPException

from . import db, userdata
from .events import bus
from .orchestrator import engine

MODES = ("ask", "plan", "act", "autonomous", "workflow")


def link_chat_tasks(project_id: str, run_id: str, request: str) -> list[dict]:
    """Connect the chat tasks for this request to the new run, so the board shows them once.

    Also save the chat assignments on the run as `chat_plan`, so the run uses those agents.
    """
    conversation = db.query_one("SELECT id FROM conversations WHERE project_id = ? ORDER BY created_at DESC LIMIT 1", (project_id,))
    if not conversation:
        return []
    text = request.strip()
    rows = db.query(
        "SELECT id, content, meta FROM messages WHERE conversation_id = ? AND role = 'user' AND meta != '{}' ORDER BY created_at DESC",
        (conversation["id"],),
    )
    for row in rows:
        if row["content"].strip() != text:
            continue
        try:
            meta = json.loads(row["meta"] or "{}")
        except Exception:  # noqa: BLE001 - a bad meta row must not block a run
            continue
        if meta.get("run_id") or not meta.get("assignments"):
            continue
        items = [item for item in meta["assignments"] if isinstance(item, dict) and item.get("agent_id")]
        if not items:
            continue
        meta["run_id"] = run_id
        db.update("messages", row["id"], {"meta": json.dumps(meta)})
        run = db.query_one("SELECT state FROM runs WHERE id = ?", (run_id,))
        try:
            state = json.loads((run or {}).get("state") or "{}")
        except Exception:  # noqa: BLE001
            state = {}
        state["chat_plan"] = [
            {"agent_id": str(item["agent_id"]), "name": str(item.get("name") or item["agent_id"]), "title": str(item.get("title") or "")}
            for item in items
        ]
        db.update("runs", run_id, {"state": json.dumps(state)})
        return state["chat_plan"]
    return []


async def start_run(project_id: str, request: str, mode: str = "act", workflow_id: str = "", source: str = "") -> dict:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    active = db.query_one("SELECT id FROM runs WHERE project_id = ? AND status IN ('running', 'paused', 'needs_approval')", (project_id,))
    if active:
        raise HTTPException(409, f"Run {active['id']} is still active for this project. Stop it first.")
    if mode not in MODES:
        raise HTTPException(400, "Mode must be ask, plan, act, autonomous or workflow")
    workflow_id = (workflow_id or "").strip()
    if mode == "workflow":
        if not workflow_id or not db.query_one("SELECT id FROM workflows WHERE id = ?", (workflow_id,)):
            raise HTTPException(400, "Workflow mode needs a saved workflow_id")
    run_id = db.new_id()
    timestamp = db.now()
    db.insert("runs", {
        "id": run_id, "project_id": project_id, "request": request, "mode": mode,
        "status": "running", "stage": "start", "state": "{}", "error": "", "tokens": 0, "cost": 0.0,
        "created_at": timestamp, "updated_at": timestamp, "workflow_id": workflow_id,
        "user_id": userdata.current_user_id(),
    })
    run = db.query_one("SELECT * FROM runs WHERE id = ?", (run_id,))
    link_chat_tasks(project_id, run_id, request)
    if source:
        db.audit("system", "run.start", f"{run_id[:8]} ({source})", 200)
    await bus.publish(f"project:{project_id}", "run.status", {"run_id": run_id, "status": "running", "source": source}, run_id)
    engine.spawn(run_id)
    return run or {}
