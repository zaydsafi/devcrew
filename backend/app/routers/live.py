"""Live view: project files as they change, and a live development server.

The development server runs in the project folder. The page reaches it through
`/api/live/{project_id}/proxy/...` so the browser does not need a second port.
"""
from __future__ import annotations

import json
import mimetypes
import os
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse, Response

from .. import access, config, db
from ..config import SKIP_DIRS
from ..tools import paths

router = APIRouter(prefix="/api/live", tags=["live"])

# project_id -> {pid, port, command, started_at, log}
SERVERS: dict[str, dict[str, Any]] = {}
MAX_SERVERS = 4

# Headers that must not reach the project server, or come back from it.
DROP_REQUEST_HEADERS = {
    "host", "connection", "accept-encoding", "cookie", "authorization",
    "proxy-authorization", "x-api-key", "content-length",
}
DROP_RESPONSE_HEADERS = {
    "content-encoding", "transfer-encoding", "connection", "set-cookie",
    "content-length", "content-security-policy", "x-frame-options",
}
SECRET_ENV_HINTS = ("KEY", "SECRET", "TOKEN", "PASSWORD", "PASSWD", "CREDENTIAL")


def _project(project_id: str, request: Request) -> dict:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    access.ensure_project_access(getattr(request.state, "user", None), project_id)
    return project


def _port_free(port: int, wait_seconds: float = 0.0) -> bool:
    """True when nothing listens on the port. Wait a little for a stopping server."""
    deadline = time.time() + max(0.0, wait_seconds)
    while True:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.3)
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return True
        if time.time() >= deadline:
            return False
        time.sleep(0.2)


def _free_port(start: int = 4100) -> int:
    for port in range(start, start + 60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise HTTPException(400, "No free port for the live server")


def _command(root: Path, port: int, project: dict[str, Any] | None = None) -> str:
    # A project command wins over the owner setting.
    saved = str((project or {}).get("dev_command") or "").strip()
    if not saved:
        saved = str(db.get_settings().get("dev_command") or "").strip()
    if saved:
        return saved.replace("{port}", str(port))
    package = root / "package.json"
    if package.is_file():
        try:
            scripts = json.loads(package.read_text("utf-8")).get("scripts") or {}
            if scripts.get("dev"):
                return "npm run dev"
        except Exception:
            pass
    if (root / "manage.py").is_file():
        return "python3 manage.py runserver 127.0.0.1:{port}"
    return "python3 -m http.server {port} --bind 127.0.0.1"


def _server_info(project_id: str, request: Request) -> dict:
    entry = SERVERS.get(project_id)
    empty = {"running": False, "port": 0, "command": "", "url": "", "log": "", "started_at": ""}
    if not entry:
        return empty
    if entry["process"].poll() is not None:
        SERVERS.pop(project_id, None)
        return empty
    # The command can hold an owner setting, so only an admin sees it.
    admin = access.is_admin(getattr(request.state, "user", None))
    return {
        "running": True,
        "port": entry["port"],
        "command": entry["command"] if admin else "",
        "url": f"/api/live/{project_id}/proxy/",
        "log": _tail(entry["log"]),
        "started_at": entry["started_at"],
    }


def _tail(name: str, limit: int = 4000) -> str:
    try:
        return Path(name).read_text("utf-8", errors="replace")[-limit:]
    except OSError:
        return ""


@router.get("/{project_id}/files")
def live_files(project_id: str, request: Request) -> dict:
    """The project tree with the change time of each file, for the live view."""
    project = _project(project_id, request)
    root = Path(project["path"]).resolve()
    entries = []
    latest = 0.0
    for entry in paths.tree(root, max_entries=600):
        item = dict(entry)
        if item.get("type") == "file":
            try:
                stat = (root / item["path"]).stat()
                item["size"] = int(stat.st_size)
                item["mtime"] = round(stat.st_mtime, 3)
                latest = max(latest, stat.st_mtime)
            except OSError:
                item["size"] = 0
                item["mtime"] = 0
        entries.append(item)
    return {
        "files": entries, "latest": latest, "server": _server_info(project_id, request),
        "static_index": (root / "index.html").is_file(),
        "dev_command": str(project.get("dev_command") or ""),
        "live_port": int(project.get("live_port") or 0),
    }


@router.get("/{project_id}/file")
def live_file(project_id: str, path: str, request: Request) -> dict:
    project = _project(project_id, request)
    if any(part in SKIP_DIRS for part in Path(path).parts):
        raise HTTPException(400, "That folder is not shown")
    try:
        content = paths.read_text(project["path"], path)
    except FileNotFoundError:
        raise HTTPException(404, "File not found") from None
    except Exception as exc:  # noqa: BLE001 - binary files and bad paths
        raise HTTPException(400, str(exc)) from None
    return {"path": path, "content": content}


@router.put("/{project_id}/settings")
def live_settings(project_id: str, request: Request, values: dict[str, Any] = Body(...)) -> dict:
    """Save the live server command and port of this project."""
    project = _project(project_id, request)
    clean: dict[str, Any] = {}
    if "dev_command" in values:
        command = str(values["dev_command"] or "").strip()
        if len(command) > 300:
            raise HTTPException(400, "The command is too long")
        clean["dev_command"] = command
    if "live_port" in values:
        try:
            port = int(values["live_port"] or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, "Port must be a number") from None
        if port and (port < 1024 or port > 65000):
            raise HTTPException(400, "Port must be 1024 to 65000, or empty")
        clean["live_port"] = port
    if clean:
        db.update("projects", project_id, clean)
    row = db.query_one("SELECT dev_command, live_port FROM projects WHERE id = ?", (project_id,)) or {}
    return {"ok": True, "dev_command": str(row.get("dev_command") or ""), "live_port": int(row.get("live_port") or 0)}


@router.get("/{project_id}/static/{path:path}")
def static_preview(project_id: str, path: str, request: Request) -> FileResponse:
    """Serve a built file of the project, so a page can be browsed without a server."""
    project = _project(project_id, request)
    root = Path(project["path"]).resolve()
    clean = path.strip().lstrip("/")
    if any(part == ".." for part in clean.split("/")) or any(part in SKIP_DIRS for part in Path(clean).parts):
        raise HTTPException(400, "Bad path")
    candidate = (root / (clean or "index.html")).resolve()
    if candidate.is_dir():
        candidate = candidate / "index.html"
    if root not in candidate.parents and candidate != root:
        raise HTTPException(400, "Bad path")
    if not candidate.is_file():
        for name in ("index.html", "public/index.html", "dist/index.html", "build/index.html"):
            if (root / name).is_file():
                candidate = root / name
                break
        else:
            raise HTTPException(404, "The project has no HTML page to browse")
    if candidate.stat().st_size > 20 * 1024 * 1024:
        raise HTTPException(400, "That file is too large to preview")
    media = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
    return FileResponse(str(candidate), media_type=media, headers={"Cache-Control": "no-store"})


@router.post("/{project_id}/server")
def start_server(project_id: str, request: Request, body: dict[str, Any] | None = Body(default=None)) -> dict:
    project = _project(project_id, request)
    info = _server_info(project_id, request)
    if info["running"]:
        return info
    root = Path(project["path"]).resolve()
    if not root.is_dir():
        raise HTTPException(400, "The project folder is missing")
    running = [pid for pid, item in SERVERS.items() if item["process"].poll() is None]
    if len(running) >= MAX_SERVERS:
        raise HTTPException(400, "Too many live servers are running. Stop one first.")
    body = body or {}
    saved_port = int(body.get("port") or project.get("live_port") or 0)
    if saved_port and not (1024 <= saved_port <= 65000):
        raise HTTPException(400, "Port must be 1024 to 65000")
    port = saved_port
    if port:
        # A restart must wait for the old process to release the port.
        if not _port_free(port, wait_seconds=6.0):
            raise HTTPException(400, f"Port {port} is in use. Pick another one.", headers={"Retry-After": "2"})
    else:
        port = _free_port()
    override = str(body.get("command") or "").strip()
    if len(override) > 300:
        raise HTTPException(400, "The command is too long")
    if override:
        project = {**project, "dev_command": override}
        db.update("projects", project_id, {"dev_command": override, "live_port": saved_port})
    command = _command(root, port, project).replace("{port}", str(port))
    log = str(config.data_dir() / "live" / f"{project_id}.log")
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    handle = open(log, "w", encoding="utf-8")  # noqa: SIM115 - kept open by the child process
    # Do not pass owner secrets (provider keys, deploy keys) to project code.
    env = {
        key: value for key, value in os.environ.items()
        if not key.startswith("DEVCREW_")
        and not any(hint in key.upper() for hint in SECRET_ENV_HINTS)
    }
    env.update({"PORT": str(port), "BROWSER": "none", "CI": "1"})
    try:
        process = subprocess.Popen(  # noqa: S602 - the command comes from the owner's settings
            command, shell=True, cwd=str(root), stdout=handle, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=env, start_new_session=True, text=True,
        )
    except OSError as exc:
        handle.close()
        raise HTTPException(400, f"Cannot start the server: {exc}") from None
    # Wait until the server accepts a connection, or stops. A fixed sleep is not enough
    # on a restart, because the old process may still hold the port for a moment.
    deadline = time.time() + 12
    while time.time() < deadline and process.poll() is None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.3)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.2)
    if process.poll() is not None:
        output = _tail(log, 2000)
        handle.close()
        raise HTTPException(400, f"The server stopped at once. Output:\n{output or '(no output)'}")
    SERVERS[project_id] = {
        "process": process, "port": port, "command": command,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "log": log,
    }
    return _server_info(project_id, request)


def _stop_entry(entry: dict[str, Any]) -> None:
    process = entry["process"]
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except OSError:
        pass
    try:
        process.wait(timeout=5)
    except Exception:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except OSError:
            pass


def stop_all_servers() -> None:
    """Stop every live server. Called when the app shuts down."""
    for entry in list(SERVERS.values()):
        _stop_entry(entry)
    SERVERS.clear()


@router.post("/{project_id}/server/restart")
def restart_server(project_id: str, request: Request) -> dict:
    """Stop the live server and start it again with the same command."""
    _project(project_id, request)
    entry = SERVERS.pop(project_id, None)
    if entry:
        _stop_entry(entry)
        _port_free(int(entry.get("port") or 0), wait_seconds=6.0)
    return start_server(project_id, request, {})


@router.delete("/{project_id}/server")
def stop_server(project_id: str, request: Request) -> dict:
    _project(project_id, request)
    entry = SERVERS.pop(project_id, None)
    if entry:
        _stop_entry(entry)
    return {"ok": True, "running": False}


@router.api_route("/{project_id}/proxy/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def proxy(project_id: str, path: str, request: Request) -> Response:
    """Send a request to the running live server, so the page can show it in a frame."""
    # The proxy must check the team, or one team could read another team's server.
    _project(project_id, request)
    entry = SERVERS.get(project_id)
    if not entry or entry["process"].poll() is not None:
        SERVERS.pop(project_id, None)
        raise HTTPException(404, "The live server is not running")
    clean = path.lstrip("/")
    if any(part == ".." for part in clean.split("/")):
        raise HTTPException(400, "Bad path")
    base = f"http://127.0.0.1:{entry['port']}"
    url = f"{base}/{clean}"
    body = await request.body()
    # Keep DevCrew's session and owner keys away from project code.
    headers = {
        key: value for key, value in request.headers.items()
        if key.lower() not in DROP_REQUEST_HEADERS
    }
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
        try:
            forwarded = await client.request(request.method, url, content=body or None, headers=headers, params=dict(request.query_params))
        except httpx.HTTPError as exc:
            return Response(f"Live server error: {exc}", status_code=502, media_type="text/plain")
    out = {key: value for key, value in forwarded.headers.items() if key.lower() not in DROP_RESPONSE_HEADERS}
    location = out.get("location", "")
    if location:
        if location.startswith(base):
            out["location"] = f"/api/live/{project_id}/proxy{location[len(base):]}"
        elif location.startswith("/") and not location.startswith("//"):
            out["location"] = f"/api/live/{project_id}/proxy{location}"
        else:
            out.pop("location", None)
    return Response(content=forwarded.content, status_code=forwarded.status_code, headers=out)
