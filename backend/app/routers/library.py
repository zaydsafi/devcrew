from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request

from .. import access, db, schemas
from ..events import bus

router = APIRouter(prefix="/api", tags=["library"])


# ------------------------------------------------------------------ prompt library
@router.get("/prompts")
def list_prompts() -> list[dict]:
    return db.query("SELECT * FROM prompts ORDER BY builtin DESC, title")


@router.post("/prompts")
def create_prompt(body: schemas.PromptIn) -> dict:
    row = {"id": f"pr-{db.new_id()[:8]}", "title": body.title.strip(), "body": body.body.strip(), "tags": body.tags.strip(), "builtin": 0, "created_at": db.now()}
    db.insert("prompts", row)
    return row


@router.delete("/prompts/{prompt_id}")
def delete_prompt(prompt_id: str) -> dict:
    row = db.query_one("SELECT * FROM prompts WHERE id = ?", (prompt_id,))
    if not row:
        raise HTTPException(404, "Prompt not found")
    if row["builtin"]:
        raise HTTPException(400, "Built-in prompts cannot be deleted")
    db.execute("DELETE FROM prompts WHERE id = ?", (prompt_id,))
    return {"ok": True}


# ------------------------------------------------------------------ knowledge documents
@router.get("/documents")
def list_documents(project_id: str) -> list[dict]:
    rows = db.query("SELECT id, project_id, name, content, created_at FROM documents WHERE project_id = ? ORDER BY created_at DESC", (project_id,))
    for row in rows:
        row["chars"] = len(row["content"])
    return rows


@router.post("/documents")
def add_document(body: schemas.DocumentIn, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    if not db.query_one("SELECT id FROM projects WHERE id = ?", (body.project_id,)):
        raise HTTPException(404, "Project not found")
    row = {"id": db.new_id(), "project_id": body.project_id, "name": body.name.strip(), "content": body.content, "created_at": db.now()}
    db.insert("documents", row)
    return {"id": row["id"], "project_id": row["project_id"], "name": row["name"], "chars": len(body.content), "created_at": row["created_at"]}


@router.delete("/documents/{document_id}")
def delete_document(document_id: str) -> dict:
    db.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    return {"ok": True}


# ------------------------------------------------------------------ team messages
@router.get("/projects/{project_id}/board")
def project_board(project_id: str, run_id: str = "", limit: int = 100) -> list[dict]:
    if run_id:
        rows = db.query("SELECT * FROM agent_messages WHERE project_id = ? AND run_id = ? ORDER BY created_at DESC LIMIT ?", (project_id, run_id, min(limit, 300)))
    else:
        rows = db.query("SELECT * FROM agent_messages WHERE project_id = ? ORDER BY created_at DESC LIMIT ?", (project_id, min(limit, 300)))
    return list(reversed(rows))


@router.post("/agent-messages")
async def post_agent_message(body: schemas.AgentMessageIn, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    project = db.query_one("SELECT * FROM projects WHERE id = ?", (body.project_id,))
    if not project:
        raise HTTPException(404, "Project not found")
    row = {
        "id": db.new_id(), "project_id": body.project_id, "run_id": body.run_id,
        "from_agent": "user", "to_agent": body.to_agent or "*", "content": body.content.strip(), "created_at": db.now(),
    }
    db.insert("agent_messages", row)
    await bus.publish(f"project:{body.project_id}", "agent.message", row, body.run_id or None)
    return row
