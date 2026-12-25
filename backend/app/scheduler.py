"""Background scheduler: due scheduled runs and Git branch triggers."""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from . import db, notify, run_start
from .tools import git

STAMP = "%Y-%m-%dT%H:%M:%SZ"
_tick_lock = asyncio.Lock()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def stamp(value: datetime) -> str:
    return value.strftime(STAMP)


def parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, STAMP).replace(tzinfo=timezone.utc)
    except Exception:
        return None


def next_time(minutes: int, start: datetime | None = None) -> str:
    base = start or _utcnow()
    return stamp(base + timedelta(minutes=max(1, int(minutes))))


def next_run(minutes: int, at_time: str = "", start: datetime | None = None) -> str:
    """Next run time. A daily HH:MM time in UTC wins over the interval."""
    if not at_time:
        return next_time(minutes, start)
    try:
        hour, minute = (int(part) for part in at_time.split(":", 1))
    except (ValueError, TypeError):
        return next_time(minutes, start)
    base = start or _utcnow()
    candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= base:
        candidate += timedelta(days=1)
    return stamp(candidate)


def _active_run(project_id: str) -> dict[str, Any] | None:
    return db.query_one(
        "SELECT id FROM runs WHERE project_id = ? AND status IN ('running', 'paused', 'needs_approval', 'stopping')",
        (project_id,),
    )


async def _launch(project_id: str, request: str, mode: str, workflow_id: str, source: str) -> tuple[dict | None, str]:
    if _active_run(project_id):
        return None, "Project already has an active run"
    try:
        run = await run_start.start_run(project_id, request, mode if mode in run_start.MODES else "act", workflow_id or "", source)
        return run, ""
    except HTTPException as exc:
        return None, str(exc.detail)


async def run_schedule_now(row: dict[str, Any], source: str = "schedule") -> dict[str, Any]:
    run, error = await _launch(row["project_id"], row["request"], row.get("mode") or "act", row.get("workflow_id") or "", source)
    now = db.now()
    values = {"last_run": now, "last_status": "started" if run else "error", "last_error": error[:500]}
    if run:
        values["last_run_id"] = run["id"]
        values["retry_count"] = 0
    if source == "schedule":
        values["next_run"] = next_run(int(row.get("interval_minutes") or 60), str(row.get("at_time") or ""))
    db.update("scheduled_tasks", row["id"], values)
    if run:
        await notify.push(row["project_id"], "info", f"Scheduled run started: {row['request'][:120]}")
    elif error:
        await notify.push(row["project_id"], "warn", f"Scheduled run skipped: {error}")
    return {"ok": bool(run), "run_id": run["id"] if run else "", "error": error}


async def check_trigger(row: dict[str, Any], interval_ok: bool = True) -> dict[str, Any]:
    branch = str(row.get("branch") or "").strip()
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (row["project_id"],))
    if not project:
        return {"ok": False, "error": "Project not found"}
    result = await git.git(project["path"], "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    now = db.now()
    if result["code"] != 0 or not result["output"].strip():
        db.update("git_triggers", row["id"], {"last_check": now, "last_error": f"Branch '{branch}' not found"})
        return {"ok": False, "error": f"Branch '{branch}' not found"}
    # git rev-parse prints the stdout in "output" together with stderr because shell merges them.
    lines = [line.strip() for line in result["output"].splitlines() if line.strip()]
    sha = lines[0] if lines else ""
    if not sha or len(sha) < 7:
        return {"ok": False, "error": "Cannot read the branch head"}
    last_sha = str(row.get("last_sha") or "")
    if not last_sha:
        db.update("git_triggers", row["id"], {"last_sha": sha, "last_check": now, "last_error": ""})
        return {"ok": True, "started": False, "sha": sha, "note": "First check saved the current commit"}
    if sha == last_sha:
        db.update("git_triggers", row["id"], {"last_check": now, "last_error": ""})
        return {"ok": True, "started": False, "sha": sha}
    if _active_run(row["project_id"]):
        db.update("git_triggers", row["id"], {"last_check": now, "last_error": "Project has an active run; will retry"})
        return {"ok": False, "error": "Project has an active run", "sha": sha}
    request_text = str(row["request"]).replace("{sha}", sha[:8]).replace("{branch}", branch)
    run, error = await _launch(row["project_id"], request_text, row.get("mode") or "act", row.get("workflow_id") or "", "git-trigger")
    db.update("git_triggers", row["id"], {
        "last_check": now, "last_error": error[:500],
        "last_sha": sha if run else last_sha,
    })
    if run:
        await notify.push(row["project_id"], "info", f"Git trigger on {branch} ({sha[:8]}) started a run")
    return {"ok": bool(run), "started": bool(run), "run_id": run["id"] if run else "", "sha": sha, "error": error}


TERMINAL_STATES = ("done", "failed", "stopped", "cancelled")


async def settle(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Check the last run of each schedule: retry a failure or start the follow-up."""
    started: list[str] = []
    for row in rows:
        run_id = str(row.get("last_run_id") or "")
        if not run_id:
            continue
        run = db.query_one("SELECT status FROM runs WHERE id = ?", (run_id,))
        if not run or run["status"] not in TERMINAL_STATES:
            continue
        status = str(run["status"])
        if status == "failed" and int(row.get("retry_count") or 0) < int(row.get("max_retries") or 0):
            launched, error = await _launch(
                row["project_id"], row["request"], row.get("mode") or "act", row.get("workflow_id") or "", "schedule-retry"
            )
            if launched:
                db.update("scheduled_tasks", row["id"], {
                    "last_run_id": launched["id"], "last_status": "retry",
                    "retry_count": int(row.get("retry_count") or 0) + 1, "last_error": "",
                })
                started.append(launched["id"])
                await notify.push(row["project_id"], "warn", f"Scheduled run failed; retry {int(row.get('retry_count') or 0) + 1} started")
            else:
                db.update("scheduled_tasks", row["id"], {"last_status": "failed", "last_error": error[:500]})
            continue
        if status == "done" and str(row.get("then_request") or "").strip() and row.get("last_status") != "chained":
            launched, error = await _launch(
                row["project_id"], str(row["then_request"]), row.get("mode") or "act", row.get("workflow_id") or "", "schedule-follow-up"
            )
            if launched:
                db.update("scheduled_tasks", row["id"], {
                    "last_run_id": launched["id"], "last_status": "chained", "last_error": "",
                })
                started.append(launched["id"])
                await notify.push(row["project_id"], "info", "Scheduled run done; follow-up run started")
            else:
                db.update("scheduled_tasks", row["id"], {"last_status": "chained", "last_error": error[:500]})
            continue
        db.update("scheduled_tasks", row["id"], {"last_status": status})
    return {"started": started}


async def tick(force: bool = False) -> dict[str, Any]:
    """Run one scheduler pass: settle earlier runs, start due schedules, check Git triggers."""
    if _tick_lock.locked():
        return {"skipped": True}
    async with _tick_lock:
        now = db.now()
        started: list[str] = []
        open_schedules = db.query("SELECT * FROM scheduled_tasks WHERE COALESCE(last_run_id, '') != ''")
        settled = await settle(open_schedules)
        started.extend(settled["started"])
        schedules = db.query("SELECT * FROM scheduled_tasks WHERE enabled = 1")
        for row in schedules:
            due = parse(row.get("next_run"))
            if not force and due is not None and due > _utcnow():
                continue
            outcome = await run_schedule_now(row, "schedule")
            if outcome.get("run_id"):
                started.append(outcome["run_id"])
        triggers = db.query("SELECT * FROM git_triggers WHERE enabled = 1")
        for row in triggers:
            last = parse(row.get("last_check"))
            minutes = max(1, int(row.get("check_minutes") or 5))
            if last is not None and (_utcnow() - last) < timedelta(minutes=minutes):
                continue
            outcome = await check_trigger(row)
            if outcome.get("run_id"):
                started.append(outcome["run_id"])
        return {"ok": True, "started": started, "time": now}


async def loop() -> None:
    try:
        seconds = max(2.0, float(os.environ.get("DEVCREW_SCHEDULER_SECONDS") or 30))
    except ValueError:
        seconds = 30.0
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - the scheduler must stay alive
            pass
        await asyncio.sleep(seconds)
