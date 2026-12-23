"""Tools API: web research, API test, database test, secret scan, MCP servers, plugins."""
from __future__ import annotations

import json
import sqlite3
import time
import urllib.parse

import httpx
from fastapi import APIRouter, HTTPException, Request

from .. import access, db, schemas
from ..tools import browser, embeddings, mcp, paths, plugins, secret_scan, web

router = APIRouter(prefix="/api", tags=["tools"])


def _settings() -> dict:
    return db.get_settings()


def _allow() -> list[str]:
    value = _settings().get("network_allow_list") or []
    return [str(item) for item in value] if isinstance(value, list) else []


# ------------------------------------------------------------------ web research
@router.post("/tools/web-research")
async def web_research(body: schemas.WebResearchIn) -> dict:
    try:
        page = await web.fetch(body.url.strip(), _allow())
    except web.WebError as exc:
        raise HTTPException(400, str(exc)) from None
    return page


# ------------------------------------------------------------------ API test tool
@router.post("/tools/browser")
async def browser_action(body: schemas.BrowserIn) -> dict:
    try:
        return await browser.run_action(
            body.action, body.url.strip(), selector=body.selector, value=body.value,
            submit_selector=body.submit_selector, allow=_allow(),
        )
    except browser.BrowserError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/tools/api-test")
async def api_test(body: schemas.ApiTestIn) -> dict:
    url = body.url.strip()
    try:
        web.check_url(url, _allow())
    except web.WebError as exc:
        raise HTTPException(400, str(exc)) from None
    headers = {str(key): str(value) for key, value in list((body.headers or {}).items())[:20]}
    kwargs: dict = {"headers": headers, "timeout": 15.0, "follow_redirects": True}
    if body.body is not None:
        if isinstance(body.body, (dict, list)):
            kwargs["json"] = body.body
        else:
            kwargs["content"] = str(body.body)
    started = time.monotonic()
    try:
        async with httpx.AsyncClient() as client:
            response = await client.request(body.method, url, **kwargs)
    except Exception as exc:  # noqa: BLE001 - network errors are user-facing
        raise HTTPException(400, f"Request failed: {str(exc)[:300]}") from None
    final_host = urllib.parse.urlparse(str(response.url)).hostname or ""
    if not web.host_allowed(final_host, _allow()):
        raise HTTPException(400, f"Redirect target host '{final_host}' is not in the network allow list")
    return {
        "status": response.status_code, "seconds": round(time.monotonic() - started, 3),
        "url": str(response.url), "content_type": response.headers.get("content-type", ""),
        "text": response.text[:20_000], "truncated": len(response.text) > 20_000,
    }


# ------------------------------------------------------------------ database test tool
@router.post("/tools/db-test")
def db_test(body: schemas.DbTestIn, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (body.project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    try:
        target = paths.safe_path(project["path"], body.path)
    except paths.OutsideProjectError as exc:
        raise HTTPException(400, str(exc)) from None
    if not target.is_file():
        raise HTTPException(404, "Database file not found in the project")
    if target.suffix.lower() not in (".sqlite", ".sqlite3", ".db"):
        raise HTTPException(400, "Only .sqlite, .sqlite3 and .db files are allowed")
    sql = body.sql.strip().rstrip(";")
    if not sql or not sql.lower().startswith(("select", "pragma", "with")):
        raise HTTPException(400, "Only read queries (SELECT, PRAGMA, WITH) are allowed")
    if ";" in sql:
        raise HTTPException(400, "Run one query at a time")
    started = time.monotonic()
    try:
        connection = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=5)
        try:
            cursor = connection.execute(sql)
            columns = [column[0] for column in (cursor.description or [])]
            rows = [list(row) for row in cursor.fetchmany(100)]
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise HTTPException(400, f"Query failed: {exc}") from None
    return {"columns": columns, "rows": rows, "row_count": len(rows), "seconds": round(time.monotonic() - started, 3)}


# ------------------------------------------------------------------ secret scan
@router.get("/projects/{project_id}/secret-scan")
def scan_project_secrets(project_id: str) -> dict:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    findings = secret_scan.scan_files(project["path"])
    return {"findings": findings, "count": len(findings)}


# ------------------------------------------------------------------ semantic search
@router.get("/projects/{project_id}/semantic-search")
def semantic_search(project_id: str, q: str, limit: int = 10) -> dict:
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    limit = max(1, min(30, limit))
    return {"query": q, "method": "local hashed embeddings (word and trigram vectors)", "results": embeddings.semantic_search(project["path"], q, limit)}


# ------------------------------------------------------------------ MCP servers
def _mcp(row: dict) -> dict:
    parsed = dict(row)
    try:
        parsed["args"] = json.loads(row.get("args") or "[]")
    except Exception:
        parsed["args"] = []
    try:
        parsed["env"] = json.loads(row.get("env") or "{}")
    except Exception:
        parsed["env"] = {}
    return parsed


@router.get("/mcp/servers")
def list_mcp_servers() -> list[dict]:
    return [_mcp(row) for row in db.query("SELECT * FROM mcp_servers ORDER BY created_at DESC")]


@router.post("/mcp/servers")
def create_mcp_server(body: schemas.McpServerIn) -> dict:
    if not body.command.strip():
        raise HTTPException(400, "Command is required")
    row = {
        "id": f"mcp-{db.new_id()[:8]}", "name": body.name.strip(), "command": body.command.strip(),
        "args": json.dumps([str(arg) for arg in body.args]), "env": json.dumps({str(k): str(v) for k, v in body.env.items()}),
        "enabled": 1, "created_at": db.now(),
    }
    db.insert("mcp_servers", row)
    return _mcp(row)


@router.delete("/mcp/servers/{server_id}")
def delete_mcp_server(server_id: str) -> dict:
    db.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
    return {"ok": True}


@router.post("/mcp/servers/{server_id}/tools")
async def mcp_server_tools(server_id: str) -> dict:
    row = db.query_one("SELECT * FROM mcp_servers WHERE id = ?", (server_id,))
    if not row:
        raise HTTPException(404, "MCP server not found")
    server = _mcp(row)
    try:
        return await mcp.list_tools(server["command"], server["args"], server["env"])
    except mcp.McpError as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/mcp/servers/{server_id}/call")
async def mcp_server_call(server_id: str, body: schemas.McpCallIn) -> dict:
    row = db.query_one("SELECT * FROM mcp_servers WHERE id = ?", (server_id,))
    if not row:
        raise HTTPException(404, "MCP server not found")
    server = _mcp(row)
    try:
        return await mcp.call_tool(server["command"], body.tool, body.arguments, server["args"], server["env"])
    except mcp.McpError as exc:
        raise HTTPException(400, str(exc)) from None


# ------------------------------------------------------------------ plugins
@router.get("/plugins")
def list_plugins() -> list[dict]:
    return plugins.list_plugins()


@router.post("/plugins")
def save_plugin(body: schemas.PluginIn) -> dict:
    try:
        info = plugins.save_plugin(body.name, body.code)
    except plugins.PluginError as exc:
        raise HTTPException(400, str(exc)) from None
    exists = db.query_one("SELECT id FROM plugins WHERE name = ?", (body.name,))
    if exists:
        db.update("plugins", exists["id"], {"enabled": 1})
    else:
        db.insert("plugins", {"id": db.new_id(), "name": body.name, "enabled": 1, "created_at": db.now()})
    return info


@router.delete("/plugins/{name}")
def delete_plugin(name: str) -> dict:
    try:
        removed = plugins.delete_plugin(name)
    except plugins.PluginError as exc:
        raise HTTPException(400, str(exc)) from None
    db.execute("DELETE FROM plugins WHERE name = ?", (name,))
    if not removed:
        raise HTTPException(404, "Plugin not found")
    return {"ok": True}


@router.post("/plugins/{name}/call")
def call_plugin(name: str, body: schemas.PluginCallIn) -> dict:
    try:
        text = plugins.call_plugin(name, body.tool, body.args)
    except plugins.PluginError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"ok": True, "result": text}
