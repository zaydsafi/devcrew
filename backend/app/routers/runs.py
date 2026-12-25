from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from .. import access, db, plans, run_start, schemas, userdata
from ..events import bus
from ..orchestrator import engine

router = APIRouter(prefix="/api", tags=["runs"])


def _run(run_id: str) -> dict:
    run = db.query_one("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not run:
        raise HTTPException(404, "Run not found")
    return run


def _decode_run(run: dict) -> dict:
    try:
        run = dict(run)
        state = json.loads(run.get("state") or "{}")
        run["state"] = state
        run["artifacts"] = state.get("artifacts", {})
        run["branch"] = state.get("branch", "")
        run["last_test"] = state.get("last_test", {})
    except Exception:
        pass
    return run


def _decode_devices(run_id: str) -> list[dict]:
    """Device actions of a run, with the device name and the reported result."""
    rows = db.query(
        "SELECT c.*, d.name AS device_name, d.kind AS device_kind FROM device_commands c "
        "LEFT JOIN devices d ON d.id = c.device_id WHERE c.run_id = ? ORDER BY c.created_at",
        (run_id,),
    )
    items: list[dict] = []
    for row in rows:
        item = dict(row)
        try:
            item["args"] = json.loads(item.get("args") or "{}")
        except Exception:
            item["args"] = {}
        items.append(item)
    return items


def _decode_task(task: dict) -> dict:
    task = dict(task)
    for field in ("depends_on", "files_changed"):
        try:
            task[field] = json.loads(task.get(field) or "[]")
        except Exception:
            task[field] = []
    return task


@router.post("/runs")
async def create_run(body: schemas.CreateRun, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (body.project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    active = db.query_one("SELECT id FROM runs WHERE project_id = ? AND status IN ('running', 'paused', 'needs_approval')", (body.project_id,))
    if active:
        raise HTTPException(409, f"Run {active['id']} is still active for this project. Stop it first.")
    if body.mode not in ("ask", "plan", "act", "autonomous", "workflow"):
        raise HTTPException(400, "Mode must be ask, plan, act, autonomous or workflow")
    plans.check_run_quota(project.get("team_id") or access.DEFAULT_TEAM, body.mode)
    workflow_id = body.workflow_id.strip()
    if body.mode == "workflow":
        if not workflow_id or not db.query_one("SELECT id FROM workflows WHERE id = ?", (workflow_id,)):
            raise HTTPException(400, "Workflow mode needs a saved workflow_id")
    run_id = db.new_id()
    timestamp = db.now()
    db.insert("runs", {
        "id": run_id, "project_id": body.project_id, "request": body.request, "mode": body.mode,
        "status": "running", "stage": "start", "state": "{}", "error": "", "tokens": 0, "cost": 0.0,
        "created_at": timestamp, "updated_at": timestamp, "workflow_id": workflow_id,
        "user_id": userdata.current_user_id(),
    })
    run_start.link_chat_tasks(body.project_id, run_id, body.request)
    run = _decode_run(_run(run_id))
    await bus.publish(f"project:{body.project_id}", "run.status", {"run_id": run_id, "status": "running"}, run_id)
    engine.spawn(run_id)
    return run


@router.get("/runs")
def list_runs(request: Request, project_id: str = "") -> list[dict]:
    user = getattr(request.state, "user", None)
    visible = access.visible_project_ids(user)
    if project_id:
        rows = db.query("SELECT * FROM runs WHERE project_id = ? ORDER BY created_at DESC LIMIT 100", (project_id,))
    else:
        rows = db.query("SELECT * FROM runs ORDER BY created_at DESC LIMIT 100")
    if visible is not None:
        rows = [row for row in rows if row["project_id"] in visible]
    return [_decode_run(row) for row in rows]


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    run = _decode_run(_run(run_id))
    run["tasks"] = [_decode_task(t) for t in db.query("SELECT * FROM tasks WHERE run_id = ? ORDER BY order_index, created_at", (run_id,))]
    run["approvals"] = db.query("SELECT * FROM approvals WHERE run_id = ? ORDER BY created_at", (run_id,))
    for approval in run["approvals"]:
        try:
            approval["payload"] = json.loads(approval["payload"] or "{}")
        except Exception:
            approval["payload"] = {}
    run["tests"] = db.query("SELECT * FROM test_results WHERE run_id = ? ORDER BY created_at", (run_id,))
    run["changes"] = db.query("SELECT * FROM file_changes WHERE run_id = ? ORDER BY created_at", (run_id,))
    run["messages"] = db.query("SELECT * FROM agent_messages WHERE run_id = ? ORDER BY created_at", (run_id,))
    run["devices"] = _decode_devices(run_id)
    run["workflow"] = None
    if run.get("workflow_id"):
        workflow = db.query_one("SELECT id, name FROM workflows WHERE id = ?", (run["workflow_id"],))
        run["workflow"] = workflow
    return run


@router.post("/runs/{run_id}/pause")
def pause_run(run_id: str) -> dict:
    run = _run(run_id)
    if run["status"] != "running":
        raise HTTPException(400, "Only a running run can be paused")
    db.update("runs", run_id, {"status": "paused", "updated_at": db.now()})
    return {"ok": True}


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: str) -> dict:
    run = _run(run_id)
    if run["status"] not in ("paused", "needs_approval"):
        raise HTTPException(400, "Run is not paused")
    if run["status"] == "needs_approval":
        pending = db.query_one("SELECT id FROM approvals WHERE run_id = ? AND status = 'pending'", (run_id,))
        if pending:
            raise HTTPException(400, "Decide the pending approval first")
    db.update("runs", run_id, {"status": "running", "updated_at": db.now()})
    engine.spawn(run_id)
    return {"ok": True}


@router.post("/runs/{run_id}/stop")
async def stop_run(run_id: str) -> dict:
    _run(run_id)
    await engine.stop_run(run_id)
    return {"ok": True}


@router.post("/runs/stop-all")
async def stop_all_runs() -> dict:
    """Emergency stop: stop every active run at once."""
    active = db.query("SELECT id FROM runs WHERE status IN ('running', 'paused', 'needs_approval', 'stopping')")
    stopped = 0
    for row in active:
        try:
            await engine.stop_run(row["id"])
        except Exception:  # noqa: BLE001 - one bad run must not block the emergency stop
            db.update("runs", row["id"], {"status": "stopped", "updated_at": db.now()})
        stopped += 1
    return {"ok": True, "stopped": stopped}


@router.post("/runs/{run_id}/steer")
async def steer_run(run_id: str, body: schemas.SteerIn) -> dict:
    """Send a live correction to one agent (or all with '*') without stopping the run."""
    run = _run(run_id)
    row = {
        "id": db.new_id(), "project_id": run["project_id"], "run_id": run_id,
        "from_agent": "user", "to_agent": body.agent_id or "*", "content": body.message.strip(), "created_at": db.now(),
    }
    db.insert("agent_messages", row)
    await bus.publish(f"project:{run['project_id']}", "agent.message", row, run_id)
    return row


@router.post("/runs/{run_id}/undo")
async def undo_run(run_id: str) -> dict:
    try:
        await engine.undo_run(run_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Undo failed: {exc}") from None
    return {"ok": True}


@router.get("/runs/{run_id}/events")
def run_events(run_id: str) -> list[dict]:
    _run(run_id)
    rows = db.query("SELECT * FROM events WHERE run_id = ? ORDER BY id", (run_id,))
    for row in rows:
        try:
            row["payload"] = json.loads(row["payload"])
        except Exception:
            row["payload"] = {}
    return rows


@router.get("/runs/{run_id}/artifact")
def run_artifact(run_id: str, name: str) -> dict:
    run = _run(run_id)
    state = json.loads(run["state"] or "{}")
    path = (state.get("artifacts") or {}).get(name)
    if not path or not Path(path).is_file():
        raise HTTPException(404, "Artifact not found")
    return {"name": name, "content": Path(path).read_text("utf-8")}


@router.get("/approvals")
def list_approvals(request: Request, status: str = "pending") -> list[dict]:
    user = getattr(request.state, "user", None)
    visible = access.visible_project_ids(user)
    rows = db.query("SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC LIMIT 50", (status,))
    if visible is not None:
        rows = [row for row in rows if (db.query_one("SELECT project_id FROM runs WHERE id = ?", (row["run_id"],)) or {}).get("project_id") in visible]
    for row in rows:
        try:
            row["payload"] = json.loads(row["payload"])
        except Exception:
            row["payload"] = {}
    return rows


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(approval_id: str, body: schemas.Decide) -> dict:
    approval = db.query_one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
    if not approval:
        raise HTTPException(404, "Approval not found")
    if approval["status"] != "pending":
        raise HTTPException(400, "Approval was already decided")
    status = "approved" if body.decision == "approve" else "rejected"
    db.update("approvals", approval_id, {"status": status, "decided_at": db.now()})
    run = _run(approval["run_id"])
    if run["status"] == "needs_approval":
        db.update("runs", approval["run_id"], {"status": "running", "updated_at": db.now()})
        engine.spawn(approval["run_id"])
    return {"ok": True, "status": status}


@router.get("/usage/summary")
def usage_summary() -> dict:
    from datetime import datetime

    totals = db.query_one("SELECT COUNT(*) AS calls, COALESCE(SUM(prompt_tokens + completion_tokens), 0) AS tokens, COALESCE(SUM(cost), 0) AS cost FROM usage") or {}
    runs = db.query_one("SELECT COUNT(*) AS total, SUM(status = 'done') AS done, SUM(status = 'failed') AS failed, SUM(status = 'stopped') AS stopped FROM runs") or {}
    by_agent = db.query(
        "SELECT agent_id, COUNT(*) AS calls, SUM(prompt_tokens + completion_tokens) AS tokens, SUM(cost) AS cost "
        "FROM usage GROUP BY agent_id ORDER BY tokens DESC"
    )
    by_model = db.query(
        "SELECT model, COUNT(*) AS calls, SUM(prompt_tokens + completion_tokens) AS tokens, SUM(cost) AS cost "
        "FROM usage GROUP BY model ORDER BY tokens DESC"
    )
    recent = db.query("SELECT * FROM usage ORDER BY created_at DESC LIMIT 50")
    task_rows = db.query("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status")
    task_stats = {row["status"]: row["n"] for row in task_rows}
    total_tasks = sum(task_stats.values())
    finished_runs = db.query("SELECT status, created_at, updated_at FROM runs WHERE status IN ('done', 'failed', 'stopped')")
    durations = []
    for row in finished_runs:
        try:
            start = datetime.strptime(row["created_at"], "%Y-%m-%dT%H:%M:%SZ")
            end = datetime.strptime(row["updated_at"], "%Y-%m-%dT%H:%M:%SZ")
            durations.append((end - start).total_seconds())
        except Exception:
            continue
    failed_runs = db.query("SELECT id, project_id, request, error, updated_at FROM runs WHERE status = 'failed' ORDER BY updated_at DESC LIMIT 5")
    total_runs = runs.get("total", 0) or 0
    return {
        "totals": {"calls": totals.get("calls", 0), "tokens": totals.get("tokens", 0), "cost": totals.get("cost", 0.0)},
        "runs": {
            "total": total_runs, "done": runs.get("done", 0) or 0, "failed": runs.get("failed", 0) or 0, "stopped": runs.get("stopped", 0) or 0,
            "success_rate": round(100.0 * (runs.get("done", 0) or 0) / total_runs, 1) if total_runs else 0.0,
            "avg_seconds": round(sum(durations) / len(durations), 1) if durations else 0.0,
        },
        "tasks": {"total": total_tasks, "done": task_stats.get("done", 0), "failed": task_stats.get("failed", 0)},
        "by_agent": by_agent, "by_model": by_model, "recent": recent, "failed_runs": failed_runs,
    }
