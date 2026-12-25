"""Scheduled runs, Git triggers, webhooks, notifications and Git webhook receiver."""
from __future__ import annotations

import os
import re
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

from .. import access, db, notify, plans, scheduler, schemas, security
from ..tools import git

router = APIRouter(prefix="/api", tags=["automation"])


def _project(project_id: str) -> dict:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    return project


def _clean_at_time(value: Any) -> str:
    """A daily time in UTC as HH:MM. An empty value means the interval is used."""
    text = str(value or "").strip()
    if not text:
        return ""
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text):
        raise HTTPException(400, "Run time must be HH:MM in UTC, for example 09:30")
    return text


def _clean_then_request(value: Any) -> str:
    return str(value or "").strip()[:20_000]


def _check_workflow(mode: str, workflow_id: str) -> str:
    workflow_id = (workflow_id or "").strip()
    if mode == "workflow":
        if not workflow_id or not db.query_one("SELECT id FROM workflows WHERE id = ?", (workflow_id,)):
            raise HTTPException(400, "Workflow mode needs a saved workflow_id")
    return workflow_id


# ------------------------------------------------------------------ schedules
@router.get("/schedules")
def list_schedules(request: Request, project_id: str = "") -> list[dict]:
    visible = access.visible_project_ids(getattr(request.state, "user", None))
    if project_id:
        rows = db.query("SELECT * FROM scheduled_tasks WHERE project_id = ? ORDER BY created_at DESC", (project_id,))
    else:
        rows = db.query("SELECT * FROM scheduled_tasks ORDER BY created_at DESC")
    return [row for row in rows if visible is None or row["project_id"] in visible]


@router.post("/schedules")
def create_schedule(body: schemas.ScheduleIn, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    project = _project(body.project_id)
    plans.check_automation(project.get("team_id") or access.DEFAULT_TEAM)
    workflow_id = _check_workflow(body.mode, body.workflow_id)
    at_time = _clean_at_time(body.at_time)
    row = {
        "id": f"sch-{db.new_id()[:8]}", "project_id": body.project_id, "request": body.request.strip(),
        "interval_minutes": body.interval_minutes, "enabled": 1 if body.enabled else 0,
        "last_run": None, "next_run": scheduler.next_run(body.interval_minutes, at_time), "created_at": db.now(),
        "mode": body.mode, "workflow_id": workflow_id, "last_error": "", "last_status": "",
        "at_time": at_time, "max_retries": body.max_retries, "retry_count": 0,
        "last_run_id": "", "then_request": _clean_then_request(body.then_request),
    }
    db.insert("scheduled_tasks", row)
    return row


@router.put("/schedules/{schedule_id}")
def update_schedule(schedule_id: str, values: dict[str, Any] = Body(...)) -> dict:
    row = db.query_one("SELECT * FROM scheduled_tasks WHERE id = ?", (schedule_id,))
    if not row:
        raise HTTPException(404, "Schedule not found")
    clean: dict[str, Any] = {}
    if "enabled" in values:
        clean["enabled"] = 1 if values["enabled"] else 0
    if "request" in values:
        request_text = str(values["request"]).strip()
        if not request_text:
            raise HTTPException(400, "Request cannot be empty")
        clean["request"] = request_text
    if "mode" in values:
        if values["mode"] not in ("act", "autonomous", "plan", "workflow"):
            raise HTTPException(400, "Mode must be act, autonomous, plan or workflow")
        clean["mode"] = values["mode"]
    if "workflow_id" in values:
        clean["workflow_id"] = str(values["workflow_id"] or "").strip()
    if "interval_minutes" in values:
        try:
            minutes = int(values["interval_minutes"])
        except (TypeError, ValueError):
            raise HTTPException(400, "interval_minutes must be a number") from None
        if minutes < 1 or minutes > 10080:
            raise HTTPException(400, "interval_minutes must be between 1 and 10080")
        clean["interval_minutes"] = minutes
    if "at_time" in values:
        clean["at_time"] = _clean_at_time(values["at_time"])
    if "max_retries" in values:
        try:
            retries = int(values["max_retries"])
        except (TypeError, ValueError):
            raise HTTPException(400, "max_retries must be a number") from None
        clean["max_retries"] = max(0, min(5, retries))
    if "then_request" in values:
        clean["then_request"] = _clean_then_request(values["then_request"])
    _check_workflow(clean.get("mode", row.get("mode") or "act"), clean.get("workflow_id", row.get("workflow_id") or ""))
    if "interval_minutes" in clean or "at_time" in clean or (clean.get("enabled") == 1 and not row.get("enabled")):
        clean["next_run"] = scheduler.next_run(
            clean.get("interval_minutes", row.get("interval_minutes") or 60),
            clean.get("at_time", row.get("at_time") or ""),
        )
    if clean.get("max_retries") is not None:
        clean["retry_count"] = 0
    if clean:
        db.update("scheduled_tasks", schedule_id, clean)
    return db.query_one("SELECT * FROM scheduled_tasks WHERE id = ?", (schedule_id,)) or row


@router.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: str) -> dict:
    db.execute("DELETE FROM scheduled_tasks WHERE id = ?", (schedule_id,))
    return {"ok": True}


@router.post("/schedules/{schedule_id}/run-now")
async def run_schedule_now(schedule_id: str) -> dict:
    row = db.query_one("SELECT * FROM scheduled_tasks WHERE id = ?", (schedule_id,))
    if not row:
        raise HTTPException(404, "Schedule not found")
    outcome = await scheduler.run_schedule_now(row, "run-now")
    if not outcome["ok"]:
        raise HTTPException(409 if "active run" in outcome["error"] else 400, outcome["error"] or "Could not start run")
    return outcome


@router.post("/schedules/tick")
async def scheduler_tick(request: Request, force: int = 0) -> dict:
    """Run one scheduler pass now. force=1 also runs schedules that are not due yet."""
    if force and not access.is_admin(getattr(request.state, "user", None)):
        raise HTTPException(403, "Only an admin can force schedules to run")
    return await scheduler.tick(force=bool(force))


# ------------------------------------------------------------------ git triggers
@router.get("/triggers")
def list_triggers(request: Request, project_id: str = "") -> list[dict]:
    visible = access.visible_project_ids(getattr(request.state, "user", None))
    if project_id:
        rows = db.query("SELECT * FROM git_triggers WHERE project_id = ? ORDER BY created_at DESC", (project_id,))
    else:
        rows = db.query("SELECT * FROM git_triggers ORDER BY created_at DESC")
    return [row for row in rows if visible is None or row["project_id"] in visible]


@router.post("/triggers")
async def create_trigger(body: schemas.TriggerIn, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    project = _project(body.project_id)
    plans.check_automation(project.get("team_id") or access.DEFAULT_TEAM)
    workflow_id = _check_workflow(body.mode, body.workflow_id)
    branch = body.branch.strip() or "main"
    result = await git.git(project["path"], "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    sha = (result["output"].splitlines()[0].strip() if result["code"] == 0 and result["output"].strip() else "")
    row = {
        "id": f"trg-{db.new_id()[:8]}", "project_id": body.project_id, "branch": branch,
        "request": body.request.strip(), "mode": body.mode, "workflow_id": workflow_id, "enabled": 1,
        "last_sha": sha, "check_minutes": body.check_minutes, "last_check": None, "last_error": "",
        "created_at": db.now(),
    }
    db.insert("git_triggers", row)
    return row


@router.delete("/triggers/{trigger_id}")
def delete_trigger(trigger_id: str) -> dict:
    db.execute("DELETE FROM git_triggers WHERE id = ?", (trigger_id,))
    return {"ok": True}


@router.post("/triggers/{trigger_id}/check")
async def check_trigger(trigger_id: str) -> dict:
    row = db.query_one("SELECT * FROM git_triggers WHERE id = ?", (trigger_id,))
    if not row:
        raise HTTPException(404, "Trigger not found")
    return await scheduler.check_trigger(row)


@router.post("/git/webhook")
async def git_webhook(request: Request, project_id: str = "", project: str = "") -> dict:
    """Receive a GitHub or GitLab push webhook and start matching triggers.

    Set DEVCREW_WEBHOOK_TOKEN to require the header X-DevCrew-Token.
    Add ?project_id=<id> to the webhook URL.
    """
    expected = os.environ.get("DEVCREW_WEBHOOK_TOKEN", "")
    if security.auth_required() and not expected:
        raise HTTPException(401, "Set DEVCREW_WEBHOOK_TOKEN to use the Git webhook on a network server")
    if expected and request.headers.get("x-devcrew-token", "") != expected:
        raise HTTPException(401, "Bad webhook token")
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    project_id = project_id or project
    if not project_id:
        raise HTTPException(400, "Add ?project_id=<id> to the webhook URL")
    _project(project_id)
    branch = str(body.get("ref") or body.get("branch") or "").replace("refs/heads/", "").strip()
    sha = str(body.get("after") or body.get("checkout_sha") or body.get("sha") or "").strip()
    if not branch:
        return {"ok": True, "started": [], "note": "No branch in payload"}
    started: list[str] = []
    for row in db.query("SELECT * FROM git_triggers WHERE project_id = ? AND branch = ? AND enabled = 1", (project_id, branch)):
        if sha and row.get("last_sha") == sha:
            continue
        outcome = await scheduler.check_trigger(row)
        # A push means the branch already moved on the remote; trust the payload sha next time.
        if sha and not outcome.get("started"):
            db.update("git_triggers", row["id"], {"last_sha": sha})
        if outcome.get("run_id"):
            started.append(outcome["run_id"])
    if started:
        db.audit("git-webhook", "git.webhook", f"{project_id[:8]} {branch}", 200)
    return {"ok": True, "branch": branch, "started": started}


# ------------------------------------------------------------------ webhooks
@router.get("/webhooks")
def list_webhooks() -> list[dict]:
    return db.query("SELECT * FROM webhooks ORDER BY created_at DESC")


@router.post("/webhooks")
def create_webhook(body: schemas.WebhookIn) -> dict:
    url = body.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "Webhook URL must start with http:// or https://")
    row = {
        "id": f"wh-{db.new_id()[:8]}", "url": url, "events": (body.events.strip() or "*")[:300],
        "enabled": 1, "created_at": db.now(),
    }
    db.insert("webhooks", row)
    return row


@router.delete("/webhooks/{webhook_id}")
def delete_webhook(webhook_id: str) -> dict:
    db.execute("DELETE FROM webhooks WHERE id = ?", (webhook_id,))
    return {"ok": True}


@router.post("/webhooks/{webhook_id}/test")
async def test_webhook(webhook_id: str) -> dict:
    row = db.query_one("SELECT * FROM webhooks WHERE id = ?", (webhook_id,))
    if not row:
        raise HTTPException(404, "Webhook not found")
    import asyncio

    status, error = await asyncio.to_thread(notify._send, row["url"], {"event": "test", "data": {"hello": "DevCrew"}, "sent_at": db.now()}, "test")
    return {"ok": status != 0, "status": status, "error": error}


# ------------------------------------------------------------------ notifications
@router.get("/notifications")
def list_notifications(request: Request, unread_only: int = 0, limit: int = 50) -> list[dict]:
    visible = access.visible_project_ids(getattr(request.state, "user", None))
    if unread_only:
        rows = db.query("SELECT * FROM notifications WHERE read = 0 ORDER BY created_at DESC LIMIT ?", (min(limit, 200),))
    else:
        rows = db.query("SELECT * FROM notifications ORDER BY created_at DESC LIMIT ?", (min(limit, 200),))
    return [row for row in rows if visible is None or not row.get("project_id") or row["project_id"] in visible]


@router.post("/notifications/read-all")
def read_all_notifications() -> dict:
    db.execute("UPDATE notifications SET read = 1 WHERE read = 0")
    return {"ok": True}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: str) -> dict:
    db.update("notifications", notification_id, {"read": 1})
    return {"ok": True}
