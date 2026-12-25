"""Live view: project files as they change, and a live development server.

The development server runs in the project folder. The page reaches it through
`/api/live/{project_id}/proxy/...` so the browser does not need a second port.
"""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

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


def _free_port(start: int = 4100) -> int:
    for port in range(start, start + 60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise HTTPException(400, "No free port for the live server")


def _command(root: Path, port: int) -> str:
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
    return {"files": entries, "latest": latest, "server": _server_info(project_id, request)}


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


@router.post("/{project_id}/server")
def start_server(project_id: str, request: Request) -> dict:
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
    port = _free_port()
    command = _command(root, port).replace("{port}", str(port))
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
    time.sleep(1.5)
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
    try:
        os.killpg(os.getpgid(entry["process"].pid), signal.SIGTERM)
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
        time.sleep(0.4)
    return start_server(project_id, request)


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
