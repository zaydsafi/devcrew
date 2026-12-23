"""Evaluation suites: run the same cases on models or agents and compare scores."""
from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, HTTPException

from .. import db, schemas
from ..orchestrator import fake
from ..orchestrator.parse import extract_json
from ..providers import llm, registry

router = APIRouter(prefix="/api", tags=["evals"])


def _suite(row: dict) -> dict:
    parsed = dict(row)
    try:
        parsed["cases"] = json.loads(row.get("cases") or "[]")
    except Exception:
        parsed["cases"] = []
    parsed["case_count"] = len(parsed["cases"])
    return parsed


def _resolve_target(target: str, settings: dict) -> tuple[str, str]:
    """Return (model, agent_id). Target can be a model id or 'agent:<id>'."""
    target = target.strip()
    provider = str(settings.get("provider") or "openrouter")
    default_model = registry.get(provider)["default_model"] if provider in registry.PROVIDERS else ""
    if target.startswith("agent:"):
        agent_id = target[6:]
        row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,))
        if not row:
            raise HTTPException(400, f"Unknown agent: {agent_id}")
        model = (row.get("model") or "").strip() or str(settings.get("default_agent_model") or "") or default_model
        return model, agent_id
    if provider == "custom" and target and "/" not in target:
        target = f"custom/{target}"
    return target, "eval"


async def _one(target: str, model: str, agent_id: str, case: dict, settings: dict) -> dict:
    prompt = str(case.get("prompt") or "")
    expect = str(case.get("expect") or "")
    expect_json = bool(case.get("expect_json"))
    started = time.monotonic()
    demo = bool(settings.get("demo_mode")) or model.startswith("fake")
    error = ""
    tokens = 0
    cost = 0.0
    used_model = model or "fake/demo"
    if demo:
        text = fake.output("code" if expect_json else "chat", prompt, prompt[:60])
        tokens = len(text) // 4
        used_model = "fake/demo"
    else:
        if not llm.litellm_available():
            text, error = "", "LiteLLM is not installed. Turn on Demo mode or run scripts/install.sh."
        else:
            try:
                result = await llm.complete(model, [{"role": "user", "content": prompt}])
                text, tokens, cost, used_model = result.text, result.tokens, result.cost, result.model
            except llm.ProviderError as exc:
                text, error = "", str(exc)
    seconds = round(time.monotonic() - started, 3)
    passed = False
    reason = ""
    if error:
        reason = error
    elif not text.strip():
        reason = "empty answer"
    elif expect_json and extract_json(text) is None:
        reason = "answer is not valid JSON"
    elif expect and expect.lower() not in text.lower():
        reason = f"expected text not found: {expect[:80]}"
    else:
        passed = True
    return {
        "target": target, "model": used_model, "agent_id": agent_id, "prompt": prompt,
        "passed": 1 if passed else 0, "score": 1.0 if passed else 0.0,
        "output": text[:4000], "reason": reason, "seconds": seconds, "tokens": tokens, "cost": cost,
    }


@router.get("/evals/suites")
def list_suites() -> list[dict]:
    return [_suite(row) for row in db.query("SELECT * FROM eval_suites ORDER BY created_at DESC")]


@router.post("/evals/suites")
def create_suite(body: schemas.EvalSuiteIn) -> dict:
    row = {
        "id": f"ev-{db.new_id()[:8]}", "name": body.name.strip(), "description": body.description.strip(),
        "cases": json.dumps([case.model_dump() for case in body.cases]), "created_at": db.now(),
    }
    db.insert("eval_suites", row)
    return _suite(row)


@router.delete("/evals/suites/{suite_id}")
def delete_suite(suite_id: str) -> dict:
    db.execute("DELETE FROM eval_results WHERE suite_id = ?", (suite_id,))
    db.execute("DELETE FROM eval_suites WHERE id = ?", (suite_id,))
    return {"ok": True}


@router.get("/evals/suites/{suite_id}/results")
def suite_results(suite_id: str) -> list[dict]:
    return db.query("SELECT * FROM eval_results WHERE suite_id = ? ORDER BY target, case_index", (suite_id,))


@router.post("/evals/suites/{suite_id}/run")
async def run_suite(suite_id: str, body: schemas.EvalRunIn) -> dict:
    row = db.query_one("SELECT * FROM eval_suites WHERE id = ?", (suite_id,))
    if not row:
        raise HTTPException(404, "Evaluation suite not found")
    suite = _suite(row)
    settings = db.get_settings()
    targets = [target.strip() for target in body.targets if target.strip()][:6]
    resolved = [(target, *_resolve_target(target, settings)) for target in targets]
    jobs = [(target, model, agent_id, index, case) for target, model, agent_id in resolved for index, case in enumerate(suite["cases"])]
    outcomes = await asyncio.gather(*(_one(target, model, agent_id, case, settings) for target, model, agent_id, _i, case in jobs))
    db.execute("DELETE FROM eval_results WHERE suite_id = ?", (suite_id,))
    now = db.now()
    for (_target, _model, _agent, index, _case), outcome in zip(jobs, outcomes):
        db.insert("eval_results", {
            "id": db.new_id(), "suite_id": suite_id, "target": outcome["target"], "case_index": index,
            "passed": outcome["passed"], "score": outcome["score"], "output": outcome["output"],
            "seconds": outcome["seconds"], "tokens": outcome["tokens"], "cost": outcome["cost"], "created_at": now,
        })
    summary: dict[str, dict] = {}
    for outcome in outcomes:
        entry = summary.setdefault(outcome["target"], {
            "target": outcome["target"], "model": outcome["model"], "passed": 0, "total": 0,
            "seconds": 0.0, "tokens": 0, "cost": 0.0, "cases": [],
        })
        entry["passed"] += outcome["passed"]
        entry["total"] += 1
        entry["seconds"] = round(entry["seconds"] + outcome["seconds"], 3)
        entry["tokens"] += outcome["tokens"]
        entry["cost"] = round(entry["cost"] + outcome["cost"], 6)
        entry["cases"].append({
            "prompt": outcome["prompt"], "passed": bool(outcome["passed"]), "reason": outcome["reason"],
            "output": outcome["output"][:1500], "seconds": outcome["seconds"],
        })
    for entry in summary.values():
        entry["pass_rate"] = round(100.0 * entry["passed"] / entry["total"], 1) if entry["total"] else 0.0
    return {"suite": {"id": suite_id, "name": suite["name"]}, "results": list(summary.values())}
