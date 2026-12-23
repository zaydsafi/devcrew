from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from .. import db, schemas
from ..orchestrator import templates

router = APIRouter(prefix="/api", tags=["workflows"])

NODE_TYPES = {"agent", "approval"}


def _row(row: dict) -> dict:
    parsed = dict(row)
    try:
        parsed["graph"] = json.loads(row.get("graph") or "{}")
    except Exception:
        parsed["graph"] = {"nodes": []}
    parsed["node_count"] = len(parsed["graph"].get("nodes") or [])
    return parsed


def validate_graph(graph: Any) -> dict:
    """Check the workflow graph. Returns a clean copy or raises HTTP 400."""
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list):
        raise HTTPException(400, "Workflow graph must be an object with a 'nodes' list")
    nodes = graph["nodes"]
    if not nodes:
        raise HTTPException(400, "A workflow needs at least one step")
    if len(nodes) > 30:
        raise HTTPException(400, "A workflow can have at most 30 steps")
    agent_ids = {row["id"] for row in db.query("SELECT id FROM agents")}
    seen: set[str] = set()
    clean: list[dict] = []
    for raw in nodes:
        if not isinstance(raw, dict):
            raise HTTPException(400, "Each step must be an object")
        node_id = str(raw.get("id") or "").strip()
        if not node_id or not node_id.replace("-", "").replace("_", "").isalnum():
            raise HTTPException(400, f"Step id must use letters, numbers, '-' or '_': {node_id!r}")
        if node_id in seen:
            raise HTTPException(400, f"Two steps use the same id: {node_id}")
        seen.add(node_id)
        kind = str(raw.get("type") or "agent")
        if kind not in NODE_TYPES:
            raise HTTPException(400, f"Step '{node_id}' has an unknown type: {kind}")
        title = str(raw.get("title") or node_id).strip()[:120]
        agent_id = str(raw.get("agent_id") or "coder-backend")
        if kind == "agent" and agent_id not in agent_ids:
            raise HTTPException(400, f"Step '{title}' uses an agent that does not exist: {agent_id}")
        try:
            repeat = max(1, min(5, int(raw.get("repeat") or 1)))
        except (TypeError, ValueError):
            raise HTTPException(400, f"Step '{title}' repeat must be a number from 1 to 5") from None
        deps = raw.get("depends_on") or []
        if not isinstance(deps, list):
            raise HTTPException(400, f"Step '{title}' depends_on must be a list")
        clean.append({
            "id": node_id, "title": title[:80], "type": kind, "agent_id": agent_id if kind == "agent" else "manager",
            "description": str(raw.get("description") or "")[:2000], "depends_on": [str(d) for d in deps],
            "repeat": repeat, "x": int(raw.get("x") or 40), "y": int(raw.get("y") or 60),
        })
    ids = {node["id"] for node in clean}
    for node in clean:
        for dep in node["depends_on"]:
            if dep == node["id"]:
                raise HTTPException(400, f"Step '{node['title']}' cannot depend on itself")
            if dep not in ids:
                raise HTTPException(400, f"Step '{node['title']}' depends on a missing step: {dep}")
    # Cycle check with Kahn's algorithm
    remaining = {node["id"]: set(node["depends_on"]) for node in clean}
    resolved: set[str] = set()
    while remaining:
        ready = [node_id for node_id, deps in remaining.items() if deps <= resolved]
        if not ready:
            raise HTTPException(400, "Workflow has a loop: steps depend on each other in a circle")
        for node_id in ready:
            resolved.add(node_id)
            del remaining[node_id]
    return {"nodes": clean}


@router.get("/workflows")
def list_workflows() -> list[dict]:
    return [_row(row) for row in db.query("SELECT * FROM workflows ORDER BY builtin DESC, name")]


@router.get("/templates")
def list_templates() -> list[dict]:
    return templates.BUILTIN_WORKFLOWS


@router.post("/workflows/from-template")
def workflow_from_template(body: schemas.FromTemplate) -> dict:
    template = next((t for t in templates.BUILTIN_WORKFLOWS if t["id"] == body.template_id), None)
    if not template:
        raise HTTPException(404, "Template not found")
    name = (body.name or f"{template['name']} copy").strip()[:80]
    row = {
        "id": f"wf-{db.new_id()[:8]}", "name": name, "description": template["description"],
        "graph": json.dumps(validate_graph(template["graph"])), "builtin": 0, "created_at": db.now(), "updated_at": db.now(),
    }
    db.insert("workflows", row)
    return _row(row)


@router.post("/workflows")
def create_workflow(body: schemas.WorkflowIn) -> dict:
    graph = validate_graph(body.graph)
    row = {
        "id": f"wf-{db.new_id()[:8]}", "name": body.name.strip(), "description": body.description.strip(),
        "graph": json.dumps(graph), "builtin": 0, "created_at": db.now(), "updated_at": db.now(),
    }
    db.insert("workflows", row)
    return _row(row)


@router.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str) -> dict:
    row = db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow_id,))
    if not row:
        raise HTTPException(404, "Workflow not found")
    return _row(row)


@router.put("/workflows/{workflow_id}")
def update_workflow(workflow_id: str, body: schemas.WorkflowIn) -> dict:
    row = db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow_id,))
    if not row:
        raise HTTPException(404, "Workflow not found")
    if row["builtin"]:
        raise HTTPException(400, "Built-in templates cannot be changed. Clone the template, then edit the copy.")
    graph = validate_graph(body.graph)
    db.update("workflows", workflow_id, {
        "name": body.name.strip(), "description": body.description.strip(), "graph": json.dumps(graph), "updated_at": db.now(),
    })
    return _row(db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow_id,)))


@router.post("/workflows/{workflow_id}/clone")
def clone_workflow(workflow_id: str) -> dict:
    row = db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow_id,))
    if not row:
        raise HTTPException(404, "Workflow not found")
    new_row = {
        "id": f"wf-{db.new_id()[:8]}", "name": f"{row['name']} copy"[:80], "description": row["description"],
        "graph": row["graph"], "builtin": 0, "created_at": db.now(), "updated_at": db.now(),
    }
    db.insert("workflows", new_row)
    return _row(new_row)


@router.delete("/workflows/{workflow_id}")
def delete_workflow(workflow_id: str) -> dict:
    row = db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow_id,))
    if not row:
        raise HTTPException(404, "Workflow not found")
    if row["builtin"]:
        raise HTTPException(400, "Built-in templates cannot be deleted")
    db.execute("DELETE FROM workflows WHERE id = ?", (workflow_id,))
    return {"ok": True}
