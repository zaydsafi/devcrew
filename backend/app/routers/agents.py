from __future__ import annotations

import json
import re

from fastapi import APIRouter, HTTPException, Request

from .. import access, db, schemas

router = APIRouter(prefix="/api", tags=["agents"])


def _agent(row: dict) -> dict:
    parsed = dict(row)
    for field in ("tools", "permissions", "limits"):
        try:
            parsed[field] = json.loads(row.get(field) or "null") or ([] if field == "tools" else {})
        except Exception:
            parsed[field] = [] if field == "tools" else {}
    parsed["output"] = row.get("output") or "text"
    parsed["enabled"] = bool(row.get("enabled", 1))
    return parsed


def _clean_tools(tools: list[str]) -> list[str]:
    unknown = [tool for tool in tools if tool not in schemas.ALLOWED_TOOLS]
    if unknown:
        raise HTTPException(400, f"Unknown tools: {', '.join(unknown)}. Allowed: {', '.join(schemas.ALLOWED_TOOLS)}")
    return list(dict.fromkeys(tools))


def _new_id(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "agent"
    candidate = base
    counter = 2
    while db.query_one("SELECT id FROM agents WHERE id = ?", (candidate,)):
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


def _permissions(tools: list[str], given: dict[str, bool] | None) -> dict[str, bool]:
    perms = {"can_write_files": "write_file" in tools, "can_run_commands": "run_command" in tools}
    if given:
        perms.update({k: bool(v) for k, v in given.items() if k in perms})
    return perms


@router.get("/agents")
def list_agents() -> list[dict]:
    return [_agent(row) for row in db.query("SELECT * FROM agents ORDER BY created_at, id")]


@router.post("/agents")
def create_agent(body: schemas.AgentIn) -> dict:
    tools = _clean_tools(body.tools)
    agent_id = _new_id(body.name)
    row = {
        "id": agent_id, "name": body.name.strip(), "role": body.role.strip(), "system_prompt": body.system_prompt,
        "model": body.model.strip(), "fallback_model": body.fallback_model.strip(), "output": body.output,
        "tools": json.dumps(tools), "permissions": json.dumps(_permissions(tools, body.permissions)),
        "limits": json.dumps(body.limits or {"max_steps": 8, "max_tokens": 24000}), "builtin": 0, "created_at": db.now(),
    }
    db.insert("agents", row)
    return _agent(row)


@router.get("/agents/export")
def export_agents() -> dict:
    keys = ("name", "role", "system_prompt", "model", "fallback_model", "output", "tools", "permissions")
    agents = []
    for row in db.query("SELECT * FROM agents ORDER BY created_at, id"):
        parsed = _agent(row)
        agents.append({key: parsed[key] for key in keys})
    return {"agents": agents, "exported_at": db.now()}


@router.post("/agents/import")
def import_agents(body: schemas.AgentImport) -> list[dict]:
    created = []
    for item in body.agents:
        data = item.model_dump()
        data["name"] = data["name"][:60]
        created.append(create_agent(schemas.AgentIn(**data)))
    return created


@router.put("/agents/{agent_id}")
def update_agent(agent_id: str, body: schemas.AgentUpdate) -> dict:
    row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,))
    if not row:
        raise HTTPException(404, "Agent not found")
    values: dict = {}
    if body.name is not None:
        values["name"] = body.name.strip()
    if body.role is not None:
        values["role"] = body.role.strip()
    if body.system_prompt is not None:
        values["system_prompt"] = body.system_prompt
    if body.model is not None:
        values["model"] = body.model.strip()
    if body.fallback_model is not None:
        values["fallback_model"] = body.fallback_model.strip()
    if body.output is not None:
        values["output"] = body.output
    if body.tools is not None:
        tools = _clean_tools(body.tools)
        values["tools"] = json.dumps(tools)
        values["permissions"] = json.dumps(_permissions(tools, body.permissions))
    elif body.permissions is not None:
        current = _agent(row)["tools"]
        values["permissions"] = json.dumps(_permissions(current, body.permissions))
    if body.enabled is not None:
        values["enabled"] = 1 if body.enabled else 0
    if values:
        db.update("agents", agent_id, values)
    return _agent(db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,)))


@router.delete("/agents/{agent_id}")
def delete_agent(agent_id: str) -> dict:
    row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,))
    if not row:
        raise HTTPException(404, "Agent not found")
    if row["builtin"]:
        raise HTTPException(400, "Built-in agents cannot be deleted. Clone one to make your own copy.")
    db.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
    return {"ok": True}


@router.post("/agents/{agent_id}/clone")
def clone_agent(agent_id: str) -> dict:
    row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,))
    if not row:
        raise HTTPException(404, "Agent not found")
    parsed = _agent(row)
    return create_agent(schemas.AgentIn(
        name=f"{parsed['name']} copy", role=parsed["role"], system_prompt=parsed["system_prompt"],
        model=parsed["model"], fallback_model=parsed["fallback_model"], output=parsed["output"],
        tools=parsed["tools"], permissions=parsed["permissions"], limits=parsed["limits"],
    ))


@router.post("/agents/{agent_id}/test")
async def test_agent(agent_id: str, body: schemas.AgentTestIn) -> dict:
    """Send one prompt to the agent's system prompt and return the answer.

    This is a try-out for the agent, not a run: it changes no files and saves no
    conversation.
    """
    from ..providers import llm

    row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,))
    if not row:
        raise HTTPException(404, "Agent not found")
    agent = _agent(row)
    settings = db.get_settings()
    model = body.model.strip() or agent.get("model") or str(settings.get("default_agent_model") or "")
    if not model:
        raise HTTPException(400, "Pick a model for this agent, or set a default model in Settings")
    messages = [
        {"role": "system", "content": agent["system_prompt"]},
        {"role": "user", "content": body.input},
    ]
    try:
        result = await llm.complete(model, messages, max_tokens=1200, retries=0)
    except Exception as exc:  # noqa: BLE001 - show the provider error to the user
        raise HTTPException(400, f"The model call failed: {exc}") from None
    return {"ok": True, "answer": result.text, "model": result.model, "tokens": result.prompt_tokens + result.completion_tokens}


@router.get("/memories")
def list_memories(project_id: str) -> list[dict]:
    return db.query("SELECT * FROM memories WHERE project_id = ? ORDER BY created_at DESC", (project_id,))


@router.post("/memories")
def add_memory(body: schemas.MemoryIn, request: Request) -> dict:
    access.ensure_body_project(getattr(request.state, "user", None), body.project_id)
    if not db.query_one("SELECT id FROM projects WHERE id = ?", (body.project_id,)):
        raise HTTPException(404, "Project not found")
    row = {"id": db.new_id(), "project_id": body.project_id, "kind": body.kind[:30], "content": body.content[:4000], "created_at": db.now()}
    db.insert("memories", row)
    return row


@router.delete("/memories/{memory_id}")
def delete_memory(memory_id: str) -> dict:
    db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
    return {"ok": True}
