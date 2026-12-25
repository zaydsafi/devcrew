"""FastAPI app: routers, login guard, audit log, WebSocket event stream, static frontend hosting."""
from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import access, db, scheduler, security, userdata
from .config import VERSION
from .events import bus
from .orchestrator import engine
from .routers import admin, agents, auth, automation, evals, integrations, library, live, me, projects, providers, runs, settings, system, tools_api, workflows

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
PUBLIC_API_PATHS = {
    "/api/health", "/api/auth/status", "/api/auth/login", "/api/auth/setup",
    "/api/auth/signup", "/api/auth/join", "/api/git/webhook",
    "/api/devices/poll", "/api/devices/result",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    # Crash recovery: continue runs that were active when the process stopped.
    app.state.recovery_task = asyncio.create_task(engine.recover_interrupted())
    # Schedules and Git branch triggers run in the background.
    app.state.scheduler_task = asyncio.create_task(scheduler.loop())
    try:
        yield
    finally:
        live.stop_all_servers()
        for task in (getattr(app.state, "scheduler_task", None), getattr(app.state, "recovery_task", None)):
            if task and not task.done():
                task.cancel()


def _team_denied(request: Request, user: dict, path: str) -> str:
    """Return an error text when a non-admin asks for a project outside their team."""
    try:
        query_pid = request.query_params.get("project_id") or request.query_params.get("project") or ""
        if query_pid:
            access.ensure_project_access(user, query_pid)
        match = re.match(r"^/api/projects/([^/]+)", path)
        if match and match.group(1) not in ("open", "new", "clone", "from-template"):
            access.ensure_project_access(user, match.group(1))
        match = re.match(r"^/api/runs/([^/]+)", path)
        if match and match.group(1) != "stop-all":
            run = db.query_one("SELECT project_id FROM runs WHERE id = ?", (match.group(1),))
            if run:
                access.ensure_project_access(user, run["project_id"])
        match = re.match(r"^/api/approvals/([^/]+)", path)
        if match:
            approval = db.query_one("SELECT run_id FROM approvals WHERE id = ?", (match.group(1),))
            run = db.query_one("SELECT project_id FROM runs WHERE id = ?", (approval["run_id"],)) if approval else None
            if run:
                access.ensure_project_access(user, run["project_id"])
        for table, prefix in (("scheduled_tasks", "/api/schedules/"), ("git_triggers", "/api/triggers/")):
            if path.startswith(prefix):
                rest = path[len(prefix):].split("/")[0]
                if rest and rest != "tick":
                    row = db.query_one(f"SELECT project_id FROM {table} WHERE id = ?", (rest,))
                    if row:
                        access.ensure_project_access(user, row["project_id"])
    except Exception as exc:  # HTTPException from access rules
        detail = getattr(exc, "detail", None)
        if detail:
            return str(detail)
    return ""


def create_app() -> FastAPI:
    app = FastAPI(
        title="DevCrew API",
        version=VERSION,
        description="A team of AI agents that plans, writes, tests, reviews and documents code on a local project folder.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:3000", "http://localhost:3000", "http://127.0.0.1:8000", "http://localhost:8000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)
        required = security.auth_required()
        user = security.user_from_request(request) if required else security.LOCAL_USER
        if required and not user and path not in PUBLIC_API_PATHS:
            if not (path == "/api/auth/setup" and not security.has_users()):
                return JSONResponse({"detail": "Login required"}, status_code=401)
        request.state.user = user
        # Private account data (own keys, devices) follows this value.
        userdata.set_current_user((user or {}).get("id"))
        if user and user.get("role") == "viewer" and request.method not in ("GET", "HEAD", "OPTIONS"):
            if path not in ("/api/auth/logout", "/api/auth/password"):
                return JSONResponse({"detail": "Viewer role cannot change data"}, status_code=403)
        if user and not access.is_admin(user):
            denied = _team_denied(request, user, path)
            if denied:
                return JSONResponse({"detail": denied}, status_code=403)
        if user and not access.is_admin(user) and path.startswith("/api/webhooks") and request.method not in ("GET", "HEAD", "OPTIONS"):
            return JSONResponse({"detail": "Only an admin can change webhooks"}, status_code=403)
        if user and not access.is_admin(user) and path.startswith(("/api/mcp", "/api/plugins")) and request.method not in ("GET", "HEAD", "OPTIONS"):
            return JSONResponse({"detail": "Only an admin can manage MCP servers and plugins"}, status_code=403)
        response = await call_next(request)
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and not path.startswith("/api/auth/"):
            actor = (user or {}).get("username") or "local"
            db.audit(actor, f"{request.method} {path}", request.url.query[:200], response.status_code)
        return response

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "name": "DevCrew", "version": VERSION, "auth_required": security.auth_required()}

    for router in (
        projects.router, providers.router, agents.router, workflows.router, library.router, runs.router,
        settings.router, auth.router, automation.router, tools_api.router, evals.router, system.router,
        admin.router, live.router, me.router, integrations.router,
    ):
        app.include_router(router)

    @app.websocket("/ws")
    async def websocket(ws: WebSocket, project_id: str = "", token: str = "") -> None:
        await ws.accept()
        if security.auth_required():
            header = ws.headers.get("authorization", "")
            bearer = header[7:].strip() if header.lower().startswith("bearer ") else ""
            ws_user = security.user_for_token(token) or security.user_for_token(bearer) or security.user_from_request(ws)
            if not ws_user:
                await ws.close(code=4401)
                return
            if project_id and not access.is_admin(ws_user) and not access.project_visible(ws_user, db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))):
                await ws.close(code=4408)
                return
        channel = f"project:{project_id}" if project_id else "global"
        queue = bus.subscribe(channel)
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20)
                    await ws.send_text(json.dumps(event))
                except asyncio.TimeoutError:
                    await ws.send_text(json.dumps({"type": "ping"}))
        except (WebSocketDisconnect, RuntimeError):
            pass
        except Exception:  # noqa: BLE001 - a closed socket must not leak its queue
            pass
        finally:
            # Always stop the stream, also after a clean close.
            bus.unsubscribe(channel, queue)

    if FRONTEND_DIST.is_dir():
        assets = FRONTEND_DIST / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/{full_path:path}")
        def spa(full_path: str):
            if full_path.startswith("api/") or full_path == "ws":
                return JSONResponse({"detail": "Not found"}, status_code=404)
            root = FRONTEND_DIST.resolve()
            candidate = (root / full_path).resolve()
            inside = candidate == root or root in candidate.parents
            if full_path and inside and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(root / "index.html"))

    return app


app = create_app()
