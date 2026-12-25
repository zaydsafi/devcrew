from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from .. import access, config, db, plans, schemas, userdata
from ..tools import index, paths, shell

router = APIRouter(prefix="/api", tags=["projects"])


def _project(project_id: str) -> dict:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    return project


def _user(request: Request | None) -> dict | None:
    return getattr(request.state, "user", None) if request is not None else None


def _team_for(user: dict | None, requested: str = "") -> str:
    """Admins can pick a team; everyone else always files projects under their own team."""
    if access.is_admin(user) and requested.strip():
        return access.ensure_team(requested)
    if access.is_admin(user):
        return access.DEFAULT_TEAM
    return access.team_of(user)


def _parent_dir(raw: str) -> Path:
    """Use the given folder, or the DevCrew workspaces folder, and create it when it is missing."""
    text = raw.strip()
    parent = Path(text).expanduser().resolve() if text else (config.data_dir() / "workspaces")
    if parent.exists() and not parent.is_dir():
        raise HTTPException(400, f"Not a folder: {parent}")
    parent.mkdir(parents=True, exist_ok=True)
    return parent


def _register(path: Path, team_id: str = access.DEFAULT_TEAM) -> dict:
    resolved = path.expanduser().resolve()
    if not resolved.is_dir():
        raise HTTPException(400, f"Not a folder: {resolved}")
    existing = db.query_one("SELECT * FROM projects WHERE path = ?", (str(resolved),))
    if existing:
        # Opening a project that was put away brings it back.
        db.update("projects", existing["id"], {"last_opened_at": db.now(), "archived": 0})
        return {**existing, "archived": 0}
    plans.check_project_quota(team_id)
    userdata.check_storage_quota(team_id)
    project = {
        "id": db.new_id(), "name": resolved.name or str(resolved), "path": str(resolved),
        "team_id": access.ensure_team(team_id), "created_at": db.now(), "last_opened_at": db.now(),
    }
    db.insert("projects", project)
    return project


def _workspaces_dir() -> Path:
    """The DevCrew workspaces folder. Make it when it is missing."""
    folder = config.data_dir() / "workspaces"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@router.get("/workspaces")
def list_workspaces(request: Request) -> list[dict]:
    """List the workspace folders, with the number of projects inside each."""
    user = _user(request)
    projects = [row for row in db.query("SELECT * FROM projects") if access.project_visible(user, row)]
    root = _workspaces_dir().resolve()
    result = []
    for child in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if not child.is_dir():
            continue
        count = sum(1 for row in projects if Path(row["path"]).parent.resolve() == child.resolve())
        result.append({"name": child.name, "path": str(child), "projects": count})
    return result


@router.post("/workspaces")
def create_workspace(body: schemas.WorkspaceIn) -> dict:
    """Make a new workspace folder. Projects are then made inside it."""
    root = _workspaces_dir()
    safe_name = "".join(ch for ch in body.name if ch.isalnum() or ch in "-_ .").strip()
    if not safe_name:
        raise HTTPException(400, "Invalid workspace name")
    target = root / safe_name
    if target.exists():
        raise HTTPException(400, "That workspace already exists")
    target.mkdir(parents=True, exist_ok=True)
    return {"name": target.name, "path": str(target.resolve()), "projects": 0}


@router.get("/projects")
def list_projects(request: Request, archived: int = 0) -> list[dict]:
    """Active projects by default; `archived=1` lists the ones put away."""
    user = _user(request)
    rows = db.query("SELECT * FROM projects ORDER BY last_opened_at DESC")
    want = bool(archived)
    return [
        {**row, "team_id": row.get("team_id") or access.DEFAULT_TEAM, "archived": bool(row.get("archived"))}
        for row in rows
        if access.project_visible(user, row) and bool(row.get("archived")) == want
    ]


@router.put("/projects/{project_id}")
def patch_project(project_id: str, body: schemas.ProjectPatch, request: Request) -> dict:
    """Move a project, rename it, or put it away. Team and name need an admin; archive is for the team."""
    user = _user(request)
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    admin = access.is_admin(user)
    if not admin:
        access.ensure_project_access(user, project_id)
        if body.team_id is not None or body.name is not None:
            raise HTTPException(403, "Only an admin can move a project or rename it")
        if body.archived is None:
            raise HTTPException(400, "Nothing to change")
    values: dict = {}
    if body.archived is not None:
        values["archived"] = 1 if body.archived else 0
    if admin and body.team_id:
        values["team_id"] = access.ensure_team(body.team_id)
    if admin and body.name is not None and body.name.strip():
        values["name"] = body.name.strip()
    if values:
        db.update("projects", project_id, values)
    return db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,)) or project


@router.post("/projects/open")
def open_project(body: schemas.OpenProject, request: Request) -> dict:
    return _register(Path(body.path), _team_for(_user(request), body.team_id))


@router.post("/projects/new")
def new_project(body: schemas.CreateProject, request: Request) -> dict:
    parent = _parent_dir(body.parent_dir)
    safe_name = "".join(ch for ch in body.name if ch.isalnum() or ch in "-_ .").strip()
    if not safe_name:
        raise HTTPException(400, "Invalid project name")
    target = parent / safe_name
    if target.exists() and any(target.iterdir()):
        raise HTTPException(400, "That folder already exists and is not empty")
    target.mkdir(parents=True, exist_ok=True)
    return _register(target, _team_for(_user(request), body.team_id))


@router.post("/projects/clone")
async def clone_project(body: schemas.CloneProject, request: Request) -> dict:
    parent = _parent_dir(body.parent_dir)
    url = body.url.strip()
    if not (url.startswith("https://") or url.startswith("http://") or url.startswith("git@") or url.startswith("ssh://")):
        raise HTTPException(400, "Use an https://, ssh:// or git@ repository URL")
    name = body.name.strip() or url.rstrip("/").split("/")[-1].removesuffix(".git")
    name = "".join(ch for ch in name if ch.isalnum() or ch in "-_.") or "repo"
    target = parent / name
    if target.exists() and any(target.iterdir()):
        raise HTTPException(400, "Target folder already exists and is not empty")
    if shutil.which("git") is None:
        raise HTTPException(400, "Git is not installed")
    result = await shell.run(["git", "clone", "--depth", "1", url, str(target)], str(parent), timeout=240)
    if result["code"] != 0:
        raise HTTPException(400, f"Clone failed: {result['output'][-500:]}")
    return _register(target, _team_for(_user(request), body.team_id))


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict:
    _project(project_id)
    # A run must not keep working on a project that no longer exists.
    db.execute(
        "UPDATE runs SET status = 'stopped', updated_at = ? WHERE project_id = ? "
        "AND status IN ('running', 'paused', 'needs_approval', 'stopping')",
        (db.now(), project_id),
    )
    db.execute(
        "UPDATE approvals SET status = 'rejected', decided_at = ? WHERE status = 'pending' "
        "AND run_id IN (SELECT id FROM runs WHERE project_id = ?)",
        (db.now(), project_id),
    )
    db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    return {"ok": True}


@router.get("/projects/{project_id}/tree")
def project_tree(project_id: str) -> list[dict]:
    project = _project(project_id)
    return paths.tree(project["path"])


@router.get("/files")
def read_file(project_id: str, path: str) -> dict:
    project = _project(project_id)
    try:
        return {"path": path, "content": paths.read_text(project["path"], path)}
    except paths.OutsideProjectError as exc:
        raise HTTPException(400, str(exc)) from exc
    except FileNotFoundError:
        raise HTTPException(404, "File not found") from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/files")
def write_file(body: schemas.WriteFile, request: Request) -> dict:
    access.ensure_body_project(_user(request), body.project_id)
    project = _project(body.project_id)
    try:
        paths.write_text(project["path"], body.path, body.content)
    except paths.OutsideProjectError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True}


@router.get("/projects/{project_id}/search")
def search(project_id: str, q: str) -> dict:
    project = _project(project_id)
    return {"symbol": index.search_symbol(project["path"], q), "ranked": index.rank_files(project["path"], q)}
