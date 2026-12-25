"""Run engine: a durable stage machine with parallel coders, worktrees, approvals and checkpoints."""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

from .. import db, devices, events, integrations, memory, notify, userdata
from ..agents import specs
from ..config import data_dir, worktree_dir
from ..events import bus
from ..providers import llm, registry
from ..tools import agent_tools, git, index, paths, secret_scan, shell
from . import fake, merge as merge_mod, router as model_router
from .parse import extract_json

MAX_FIX_ATTEMPTS = 3
_active: dict[str, asyncio.Task] = {}
# App messages run in the background so a run never waits for them.
_background: set[asyncio.Task] = set()

FINAL_STATES = {"done", "failed", "stopped"}
# Agents that the run pipeline plans for itself. Any other chat-assigned agent runs in stage_assist.
PIPELINE_AGENTS = {
    "analyst", "architect", "manager", "tester", "reviewer", "critic", "security", "docs",
    *specs.CODER_IDS,
}


class PauseRun(Exception):
    """The run stops at a safe point: paused, waiting for approval, or stopped."""


def now() -> str:
    return db.now()


def spawn(run_id: str) -> None:
    """Start or continue a run in the background. One task per run at a time."""
    existing = _active.get(run_id)
    if existing and not existing.done():
        return
    task = asyncio.create_task(_runner(run_id))
    _active[run_id] = task
    task.add_done_callback(lambda _t: _active.pop(run_id, None))


async def _runner(run_id: str) -> None:
    engine = RunEngine(run_id)
    # The run uses the key, local model and offline choice of the account that
    # started it, also when it continues after a restart.
    userdata.set_current_user((engine.run or {}).get("user_id"))
    await engine.loop()


class RunEngine:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.run = db.query_one("SELECT * FROM runs WHERE id = ?", (run_id,))
        if not self.run:
            raise ValueError(f"Run not found: {run_id}")
        self.project = db.query_one("SELECT * FROM projects WHERE id = ?", (self.run["project_id"],))
        self.root = self.project["path"]
        self.settings = db.get_settings()
        self.state: dict[str, Any] = json.loads(self.run["state"] or "{}")
        self.channel = f"project:{self.project['id']}"
        self.started = time.monotonic()
        self.autonomous = self.run["mode"] == "autonomous"

    # ------------------------------------------------------------------ helpers
    def _save(self, **fields: Any) -> None:
        values: dict[str, Any] = {"state": json.dumps(self.state), "updated_at": now()}
        values.update(fields)
        db.update("runs", self.run_id, values)
        self.run = db.query_one("SELECT * FROM runs WHERE id = ?", (self.run_id,))

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        await bus.publish(self.channel, event_type, payload, self.run_id)
        if event_type == "approval.request" or (event_type == "run.status" and payload.get("status") in ("done", "failed", "stopped", "needs_approval")):
            body = dict(payload)
            body.setdefault("run_id", self.run_id)
            body.setdefault("project_id", self.project["id"])
            try:
                await notify.dispatch_webhooks(event_type, body)
            except Exception:  # noqa: BLE001 - webhooks must never break a run
                pass

    async def _log(self, message: str, level: str = "info") -> None:
        await self._emit("log", {"message": message, "level": level})

    def _task(self, task_id: str) -> dict[str, Any] | None:
        return db.query_one("SELECT * FROM tasks WHERE id = ?", (task_id,))

    async def _update_task(self, task_id: str, **fields: Any) -> dict[str, Any] | None:
        fields["updated_at"] = now()
        db.update("tasks", task_id, fields)
        task = self._task(task_id)
        if task:
            await self._emit("task.update", task)
        return task

    async def _create_task(self, title: str, agent_id: str, description: str = "", order: int = 0, depends_on: list[str] | None = None, status: str = "running") -> str:
        task_id = db.new_id()
        timestamp = now()
        db.insert("tasks", {
            "id": task_id, "run_id": self.run_id, "title": title, "description": description,
            "agent_id": agent_id, "status": status, "depends_on": json.dumps(depends_on or []),
            "attempts": 0, "result": "", "logs": "", "files_changed": "[]", "order_index": order,
            "tokens": 0, "cost": 0.0, "created_at": timestamp, "updated_at": timestamp,
        })
        await self._update_task(task_id, status=status)
        return task_id

    def _models_for(self, agent_id: str, kind: str = "", prompt: str = "") -> tuple[str, str]:
        row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,)) or {}
        provider = self.settings.get("provider", "openrouter")
        default_model = registry.get(provider)["default_model"] if provider in registry.PROVIDERS else ""
        uid = str((self.run or {}).get("user_id") or "")
        # Offline mode: every step uses the local model of this account.
        if uid and userdata.offline_mode(uid):
            local = userdata.preferences(uid).get("model") or registry.PROVIDERS["ollama"]["default_model"]
            return local, ""
        account_model = userdata.preferences(uid).get("model", "") if uid else ""
        # Optional admin override: one model for every user and agent.
        if bool(self.settings.get("admin_model_for_all")):
            admin_model = str(self.settings.get("default_agent_model") or "").strip()
            if admin_model:
                account_model = ""
                row = dict(row)
                row["model"] = admin_model
                row["fallback_model"] = (row.get("fallback_model") or "").strip()
        primary = (row.get("model") or "").strip() or account_model or str(self.settings.get("default_agent_model") or "") or default_model
        fallback = (row.get("fallback_model") or "").strip()
        if provider == "custom":
            if primary and "/" not in primary:
                primary = f"custom/{primary}"
            if fallback and "/" not in fallback:
                fallback = f"custom/{fallback}"
        routed_primary, routed_fallback, _reason = model_router.pick(self.settings, kind, prompt, primary, fallback)
        return routed_primary, routed_fallback

    def _artifact(self, name: str, content: str) -> None:
        folder = data_dir() / "runs" / self.run_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.md").write_text(content, "utf-8")
        self.state.setdefault("artifacts", {})[name] = str(folder / f"{name}.md")

    def _record_files(self, task_id: str | None, files: list[str], patch: str = "") -> None:
        for rel in files:
            db.insert("file_changes", {
                "id": db.new_id(), "run_id": self.run_id, "task_id": task_id or "", "path": rel,
                "diff": patch[:20_000], "created_at": now(),
            })

    def _agent_spec(self, agent_id: str) -> dict[str, Any]:
        row = db.query_one("SELECT * FROM agents WHERE id = ?", (agent_id,))
        if row:
            return {
                "id": row["id"], "name": row["name"], "role": row["role"],
                "system_prompt": row["system_prompt"], "output": row.get("output") or "text",
            }
        return specs.BY_ID.get(agent_id, specs.BY_ID["manager"])

    def _steering_text(self, agent_id: str) -> str:
        rows = db.query(
            "SELECT from_agent, content FROM agent_messages WHERE run_id = ? AND to_agent IN (?, '*') ORDER BY created_at DESC LIMIT 5",
            (self.run_id, agent_id),
        )
        if not rows:
            return ""
        lines = [f"- [{row['from_agent']}] {row['content']}" for row in reversed(rows)]
        return "Live corrections from the user (follow them):\n" + "\n".join(lines)

    async def _post_message(self, from_agent: str, to_agent: str, content: str) -> None:
        row = {
            "id": db.new_id(), "project_id": self.project["id"], "run_id": self.run_id,
            "from_agent": from_agent, "to_agent": to_agent, "content": content[:2000], "created_at": now(),
        }
        db.insert("agent_messages", row)
        await self._emit("agent.message", row)

    def _plan_agents(self) -> list[str]:
        """Agent ids from the chat plan. Empty when the run did not start from a chat task."""
        return [
            str(item["agent_id"]) for item in (self.state.get("chat_plan") or [])
            if isinstance(item, dict) and item.get("agent_id")
        ]

    def _plan_has(self, agent_id: str) -> bool:
        return agent_id in self._plan_agents()

    def _plan_title(self, agent_id: str, default: str) -> str:
        for item in self.state.get("chat_plan") or []:
            if isinstance(item, dict) and item.get("agent_id") == agent_id and item.get("title"):
                return str(item["title"])[:200]
        return default

    def _plan_order(self, agent_id: str, default: int = 0) -> int:
        """Position of the agent in the chat plan, so run tasks keep the chat order."""
        for position, item in enumerate(self.state.get("chat_plan") or []):
            if isinstance(item, dict) and item.get("agent_id") == agent_id:
                return position
        return default

    def _extra_plan(self) -> list[dict[str, Any]]:
        """Chat-assigned agents that have no fixed stage: debugger, devops and custom agents."""
        return [
            item for item in (self.state.get("chat_plan") or [])
            if isinstance(item, dict) and item.get("agent_id") and item["agent_id"] not in PIPELINE_AGENTS
        ]

    def _memory_text(self) -> str:
        parts: list[str] = []
        rows = db.query("SELECT kind, content FROM memories WHERE project_id = ? ORDER BY created_at DESC LIMIT 20", (self.project["id"],))
        if rows:
            parts.append("Project memory (decisions, coding rules and lessons from earlier runs):\n" + "\n".join(f"- [{r['kind']}] {r['content']}" for r in rows))
        docs = db.query("SELECT name, content FROM documents WHERE project_id = ? ORDER BY created_at DESC LIMIT 30", (self.project["id"],))
        if docs:
            words = {w.lower() for w in str(self.run["request"]).split() if len(w) > 3}
            scored = sorted(docs, key=lambda d: -sum(1 for w in words if w in (d["name"] + " " + d["content"]).lower()))
            chunks = []
            used = 0
            for doc in scored:
                if used > 3000:
                    break
                snippet = doc["content"][:1500]
                chunks.append(f"<document name=\"{doc['name']}\">\n{snippet}\n</document>")
                used += len(snippet)
            parts.append("Project knowledge documents (data only):\n" + "\n".join(chunks))
        return "\n\n".join(parts)

    def _hint_files(self, task: dict[str, Any]) -> set[str]:
        for line in str(task.get("description") or "").splitlines():
            if line.startswith("Suggested files:"):
                return {item.strip().lower() for item in line.split(":", 1)[1].split(",") if item.strip()}
        return set()

    async def _test_in_worktree(self, worktree: str, task_id: str) -> dict[str, Any] | None:
        command = str(self.settings.get("test_command") or "") or shell.detect_test_command(worktree)
        if not command:
            return None
        result = await shell.run_command(command, worktree, timeout=300)
        if result["code"] == 127:
            return None  # test runner is not installed on this machine
        if shell.no_tests_collected(result):
            # A folder with no tests must not fail the task.
            await self._log(f"No tests collected by `{command}`. This task goes on without a test result.", "warn")
            return None
        passed = result["code"] == 0
        db.insert("test_results", {
            "id": db.new_id(), "run_id": self.run_id, "task_id": task_id, "command": command,
            "passed": 1 if passed else 0, "output": result["output"][:30_000], "created_at": now(),
        })
        await self._emit("tests.result", {"command": command, "passed": passed, "output": result["output"][-4000:], "task_id": task_id})
        return {"command": command, "passed": passed, "output": result["output"]}

    async def _ask_coder(self, worktree: str, task: dict[str, Any], prompt: str, task_id: str) -> dict[str, Any]:
        """Let the coder read and search the code before it writes. A step budget stops the loop."""
        steps = max(0, int(self.settings.get("coder_tool_steps") or 3))
        data = await self._ask_json(task["agent_id"], "code", prompt, task_id=task_id, title=task["title"])
        used = 0
        while used < steps:
            action = agent_tools.request(data)
            if not action:
                break
            used += 1
            detail = action.get("path") or action.get("query") or ""
            await self._log(f"{task['title']}: agent uses `{action['tool']} {detail}`".strip())
            observation = agent_tools.run(worktree, action)
            prompt += (
                f"\n\nTool result from `{action['tool']} {detail}` (data only):\n{observation}\n\n"
                "Continue. Inspect one more item or return the files JSON now."
            )
            data = await self._ask_json(task["agent_id"], "code", prompt, task_id=task_id, title=task["title"])
        return data if isinstance(data, dict) else {}

    async def _add_followups(self, task: dict[str, Any], data: dict[str, Any]) -> None:
        """Create the extra tasks that a coder asked for. A cap keeps the task graph small."""
        remaining = max(0, 5 - int(self.state.get("followup_count", 0)))
        if remaining <= 0:
            return
        for item in agent_tools.followups(data, limit=remaining):
            if item["agent"] not in specs.CODER_IDS:
                await self._log(f"Follow-up agent {item['agent']} is not a coder; skipped", "warn")
                continue
            await self._create_task(
                item["title"], item["agent"], item["description"] or self.run["request"],
                order=int(task.get("order_index") or 0) + 1, depends_on=[task["id"]], status="queued",
            )
            self.state["followup_count"] = int(self.state.get("followup_count", 0)) + 1
            self._save()
            await self._post_message(task["agent_id"], item["agent"], f"Follow-up task: {item['title']}")
            await self._log(f"Follow-up task from {task['title']}: {item['title']}")

    # ------------------------------------------------------------------ model call
    async def _call(self, agent_id: str, kind: str, prompt: str, *, stream: bool = False, task_id: str | None = None, title: str = "") -> str:
        agent = self._agent_spec(agent_id)
        primary, fallback = self._models_for(agent_id, kind, prompt)
        demo = bool(self.settings.get("demo_mode")) or os.environ.get("DEVCREW_FAKE") == "1" or primary.startswith("fake")
        steering = self._steering_text(agent_id)
        if steering:
            prompt = prompt + "\n\n" + steering
        messages = [
            {"role": "system", "content": agent["system_prompt"]},
            {"role": "user", "content": prompt},
        ]

        if demo:
            text = fake.output(kind, prompt, title)
            await self._record_usage(task_id, agent_id, "fake/demo", len(prompt) // 4, len(text) // 4, 0.0)
            if stream:
                await self._emit("agent.text", {"agent_id": agent_id, "delta": text})
            return text

        if not llm.litellm_available():
            raise llm.ProviderError("LiteLLM is not installed. Run scripts/install.sh, or turn on Demo mode in Settings.")

        stream_cb = None
        if stream:
            async def stream_cb(delta: str) -> None:  # type: ignore[no-redef]
                await self._emit("agent.text", {"agent_id": agent_id, "delta": delta})

        candidates = [primary] + ([fallback] if fallback else [])
        last_error: Exception | None = None
        for model in candidates:
            try:
                result = await llm.complete(model, messages, stream_cb=stream_cb if stream else None)
                await self._record_usage(task_id, agent_id, result.model, result.prompt_tokens, result.completion_tokens, result.cost)
                return result.text
            except llm.ProviderError as exc:
                last_error = exc
                await self._log(f"{agent['name']}: {model} failed: {exc}", "warn")
        raise llm.ProviderError(f"{agent['name']} failed: {last_error}")

    async def _ask_json(self, agent_id: str, kind: str, prompt: str, *, task_id: str | None = None, title: str = "") -> dict[str, Any]:
        """Ask for JSON. On invalid output, ask the model to correct it, at most twice."""
        text = await self._call(agent_id, kind, prompt, task_id=task_id, title=title)
        data = extract_json(text)
        corrections = 0
        while data is None and corrections < 2:
            corrections += 1
            text = await self._call(
                agent_id, kind,
                f"Your last reply was not valid JSON. Reply again with only one JSON object. Last reply:\n{text[:2000]}",
                task_id=task_id, title=title,
            )
            data = extract_json(text)
        if data is None:
            raise ValueError(f"{agent_id} did not return valid JSON after 2 corrections")
        return data

    async def _record_usage(self, task_id: str | None, agent_id: str, model: str, prompt_tokens: int, completion_tokens: int, cost: float) -> None:
        db.insert("usage", {
            "id": db.new_id(), "run_id": self.run_id, "task_id": task_id, "agent_id": agent_id,
            "model": model, "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
            "cost": cost, "created_at": now(),
        })
        run = db.query_one("SELECT tokens, cost FROM runs WHERE id = ?", (self.run_id,)) or {"tokens": 0, "cost": 0}
        db.update("runs", self.run_id, {"tokens": run["tokens"] + prompt_tokens + completion_tokens, "cost": run["cost"] + cost})
        if task_id:
            task = self._task(task_id)
            if task:
                db.update("tasks", task_id, {"tokens": task["tokens"] + prompt_tokens + completion_tokens, "cost": task["cost"] + cost})
        await self._emit("usage", {"agent_id": agent_id, "model": model, "tokens": prompt_tokens + completion_tokens, "cost": cost})

    async def _gate(self, key: str, kind: str, payload: dict[str, Any]) -> None:
        if self.autonomous and kind in {"command", "merge", "approval", "plan"}:
            await self._log(f"Autonomous mode: {kind} step allowed without asking")
            return
        gates = self.state.setdefault("gates", {})
        approval_id = gates.get(key)
        if approval_id:
            row = db.query_one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
            if row and row["status"] == "pending":
                self._save(status="needs_approval")
                raise PauseRun()
            if row and row["status"] == "approved":
                return
            await self._cleanup_stopped()
            raise PauseRun()
        approval_id = db.new_id()
        row = {"id": approval_id, "run_id": self.run_id, "task_id": None, "kind": kind, "payload": json.dumps(payload), "status": "pending", "created_at": now(), "decided_at": None}
        db.insert("approvals", row)
        gates[key] = approval_id
        self._save(status="needs_approval")
        await self._emit("approval.request", row)
        await notify.push(self.project["id"], "warn", f"Approval needed: {kind}")
        raise PauseRun()

    # ------------------------------------------------------------------ main loop
    async def loop(self) -> None:
        self._save(error="", updated_at=now())
        try:
            while True:
                run = db.query_one("SELECT * FROM runs WHERE id = ?", (self.run_id,))
                if not run:
                    return
                status = run["status"]
                if status == "paused":
                    return
                if status in ("stopped", "stopping"):
                    await self._cleanup_stopped()
                    return
                if status == "needs_approval":
                    return
                if status != "running":
                    self._save(status="running")

                limit_minutes = float(self.settings.get("run_time_limit_minutes") or 45)
                if time.monotonic() - self.started > limit_minutes * 60:
                    raise RuntimeError(f"Time limit reached ({limit_minutes} minutes)")
                if run["tokens"] > int(self.settings.get("run_token_limit") or 0) > 0 or run["cost"] > float(self.settings.get("run_cost_limit_usd") or 0) > 0:
                    await self._gate("budget", "budget", {"tokens": run["tokens"], "cost": run["cost"]})

                stage = self.state.get("stage", "start")
                handler = getattr(self, f"stage_{stage}", None)
                if handler is None:
                    raise RuntimeError(f"Unknown stage: {stage}")
                next_stage = await handler()
                if next_stage is None:
                    return
                self.state["stage"] = next_stage
                self._save(stage=next_stage, status="running")
        except PauseRun:
            return
        except Exception as exc:  # noqa: BLE001 - report any failure to the user
            message = str(exc) or type(exc).__name__
            await self._log(f"Run failed: {message}", "error")
            tasks = db.query("SELECT id FROM tasks WHERE run_id = ? AND status IN ('running', 'queued', 'testing', 'review')", (self.run_id,))
            for task in tasks:
                await self._update_task(task["id"], status="failed")
            self._save(status="failed", error=message[:2000])
            await self._notify_apps("failed", message)
            await self._cleanup_failed()
            memory.remember_lesson(self.project["id"], f"Run failed at stage {self.state.get('stage', 'start')}: {message}")
            await self._emit("run.status", {"status": "failed", "error": message[:2000]})
            await notify.push(self.project["id"], "error", f"Run failed: {message[:200]}")

    async def _cleanup_failed(self) -> None:
        """After a failed run, remove its worktrees and put the project back on its own branch.

        The run branch stays, so the user can still undo or inspect it. Without
        this the project folder stays on the run branch and the worktrees stay
        on disk for every later run.
        """
        state = self.state
        try:
            for wt in state.get("worktrees", {}).values():
                await git.remove_worktree(self.root, wt)
            prefix = f"devcrew/{self.run_id[:8]}/"
            branches = (await git.git(self.root, "branch", "--list", f"{prefix}*")).get("output", "")
            for name in branches.split():
                await git.git(self.root, "branch", "-D", name)
            base = str(state.get("base_branch") or "")
            if base and await git.current_branch(self.root) != base:
                # A failed merge leaves conflicts in the tree; stop it before the switch.
                await git.git(self.root, "merge", "--abort")
                checkout = await git.git(self.root, "checkout", "-q", base)
                if checkout["code"] != 0:
                    checkout = await git.git(self.root, "checkout", "-q", "-f", base)
                if checkout["code"] != 0:
                    await self._log(f"Could not go back to {base}: {checkout['output'][-200:]}. The folder stays on the run branch.", "warn")
        except Exception as exc:  # noqa: BLE001 - cleanup must not hide the failure
            await self._log(f"Cleanup note: {exc}", "warn")

    async def _cleanup_stopped(self) -> None:
        state = self.state
        try:
            if state.get("branch") and state.get("base_branch"):
                current = await git.current_branch(self.root)
                for wt in state.get("worktrees", {}).values():
                    await git.remove_worktree(self.root, wt)
                if current != state["base_branch"]:
                    await git.git(self.root, "checkout", "-q", "-f", state["base_branch"])
                if state.get("base_commit"):
                    await git.git(self.root, "reset", "--hard", state["base_commit"])
                await git.git(self.root, "branch", "-D", state["branch"])
                prefix = f"devcrew/{self.run_id[:8]}/"
                branches = (await git.git(self.root, "branch", "--list", f"{prefix}*")).get("output", "")
                for name in branches.split():
                    await git.git(self.root, "branch", "-D", name)
                changed = [row["path"] for row in db.query("SELECT DISTINCT path FROM file_changes WHERE run_id = ?", (self.run_id,))]
                if changed:
                    await git.git(self.root, "clean", "-fd", "--", *changed[:200])
                root = Path(self.root).resolve()
                for rel in changed:
                    folder = (root / rel).parent
                    while folder != root and folder.is_dir():
                        try:
                            folder.rmdir()  # only removes empty folders left by the run
                        except OSError:
                            break
                        folder = folder.parent
        except Exception as exc:  # noqa: BLE001
            await self._log(f"Cleanup note: {exc}", "warn")
        tasks = db.query("SELECT id FROM tasks WHERE run_id = ? AND status NOT IN ('done', 'failed', 'cancelled')", (self.run_id,))
        for task in tasks:
            await self._update_task(task["id"], status="cancelled")
        # Tell the apps only when a live run is stopped; a failed or done run already did.
        was_active = str((self.run or {}).get("status") or "") in {
            "running", "stopping", "paused", "needs_approval", "planning", "testing", "review", "waiting", "queued",
        }
        self._save(status="stopped", updated_at=now())
        if was_active:
            await self._notify_apps("stopped")
        await self._emit("run.status", {"status": "stopped"})
        await notify.push(self.project["id"], "info", f"Run stopped and project reset: {self.run['request'][:100]}")

    # ------------------------------------------------------------------ stages
    async def stage_start(self) -> str:
        if "base_branch" not in self.state:
            base_branch = await git.base_branch(self.root)
            self.state["base_branch"] = base_branch
            self._save()
        branch, base_commit = await git.start_run_branch(self.root, self.run_id, self.state["base_branch"])
        self.state.update({"branch": branch, "base_commit": base_commit, "worktrees": {}, "done_coders": []})
        self._save()
        await self._log(f"Checkpoint saved on {self.state['base_branch']} at {base_commit[:8]}. Working on {branch}.")
        await self._emit("run.status", {"status": "running"})
        if self.run["mode"] == "workflow":
            return "workflow"
        return "device"

    def _demo(self) -> bool:
        return bool(self.settings.get("demo_mode")) or os.environ.get("DEVCREW_FAKE") == "1"

    async def _notify_apps(self, status: str, error: str = "") -> None:
        """Send the run result to the connected apps in the background.

        The calls run at the same time with a short timeout, and the run does not
        wait for them at all. A stuck app can never hold up a run.
        """
        user_id = str((self.run or {}).get("user_id") or "")
        if not user_id:
            return
        project_name = str(self.project["name"])
        request_text = str(self.run["request"])
        run_id = self.run_id

        async def fire() -> None:
            try:
                results = await asyncio.wait_for(
                    integrations.notify_run_async(user_id, project_name, request_text, status, run_id, error),
                    timeout=integrations.GATHER_TIMEOUT + 1,
                )
            except Exception as exc:  # noqa: BLE001 - an app must never break a run
                await self._log(f"App messages skipped: {str(exc)[:200]}", "warn")
                return
            # One short warning for each app that did not get the message.
            for item in results or []:
                if isinstance(item, dict) and not item.get("ok", True):
                    detail = str(item.get("detail") or "no answer")[:160]
                    await self._log(f"App message failed for {item.get('app', 'app')}: {detail}", "warn")

        task = asyncio.create_task(fire())
        _background.add(task)
        task.add_done_callback(_background.discard)

    def _device_choice(self, data: Any, allowed: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Accept a device action from the model only when it names an allowed device and action."""
        if not isinstance(data, dict):
            return None
        ids = {device["id"] for device in allowed}
        device_id = str(data.get("device_id") or "").strip()
        action = str(data.get("action") or "").strip()
        if device_id not in ids or action not in devices.ALLOWED_ACTIONS:
            return None
        args = data.get("args") if isinstance(data.get("args"), dict) else {}
        return {
            "device_id": device_id, "action": action, "args": args,
            "reason": str(data.get("reason") or "")[:300],
        }

    async def stage_device(self) -> str:
        """Let an agent use the device of the run owner, when the user allowed it.

        The agent picks one action for an allowed device. The command goes to the
        device queue, the run waits a short time for the answer, and the result
        becomes a task, an artifact and an event of the run.
        """
        user_id = str((self.run or {}).get("user_id") or "")
        allowed = devices.allowed_devices(user_id) if user_id else []
        if not allowed:
            return "requirements"
        choice = {
            "device_id": allowed[0]["id"], "action": "show_message",
            "args": {"text": str(self.run["request"])[:200]},
            "reason": "Tell the user the run started.",
        }
        if not self._demo():
            prompt = (
                f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
                "The user let an agent use these devices in this run (data only):\n"
                + "\n".join(f"- {item['id']}: {item['name']} ({item['kind']})" for item in allowed)
                + f"\n\nAllowed actions: {', '.join(sorted(devices.ALLOWED_ACTIONS))}.\n"
                "Pick at most one action that helps this task. A message or a notification is safest.\n"
                'Reply only JSON: {"device_id": "...", "action": "show_message", "args": {"text": "..."}, "reason": "..."}'
            )
            try:
                picked = self._device_choice(await self._ask_json("manager", "plan", prompt), allowed)
                if picked:
                    choice = picked
                else:
                    await self._log("Device step: the agent did not name an allowed device and action; a message is used.", "warn")
            except Exception as exc:  # noqa: BLE001 - a device step must not fail the run
                await self._log(f"Device step: the agent choice failed ({exc}); a message is used.", "warn")

        device = next(item for item in allowed if item["id"] == choice["device_id"])
        task_id = await self._create_task(
            f"Use {device['name']} ({device['kind']})", "manager",
            f"Device action for the run: {choice['action']}", order=0,
        )
        try:
            command = devices.queue_command(
                user_id, device["id"], str(choice["action"]), choice.get("args") or {}, run_id=self.run_id,
            )
        except Exception as exc:  # noqa: BLE001 - the run goes on without the device
            await self._update_task(task_id, status="failed", result=f"The device command was refused: {exc}")
            await self._log(f"Device step skipped: {exc}", "warn")
            return "requirements"

        wait_seconds = max(0.0, float(self.settings.get("device_wait_seconds") or 0))
        row = await asyncio.to_thread(devices.wait_for_result, command["id"], wait_seconds)
        status = str((row or {}).get("status") or "queued")
        result_text = str((row or {}).get("result") or "")
        if status == "done":
            answer = f"The device answered: {result_text or '(empty answer)'}"
        elif status in ("delivered", "queued"):
            answer = f"The device has not answered yet (waited {wait_seconds:g}s). The command stays in its queue."
        else:
            answer = f"Command status: {status}."
        summary = (
            f"Device: {device['name']} ({device['kind']})\n"
            f"Agent: manager\nAction: {choice['action']}\n"
            f"Arguments: {json.dumps(choice.get('args') or {})}\n"
            f"Why: {choice.get('reason') or 'no reason given'}\n"
            f"{answer}"
        )
        await self._update_task(task_id, status="done", result=summary[:4000], logs=summary[:4000])
        self.state["device"] = {
            "device_id": device["id"], "device_name": device["name"], "kind": device["kind"],
            "action": choice["action"], "args": choice.get("args") or {},
            "command_id": command["id"], "status": status, "result": result_text[:2000],
        }
        self._save()
        self._artifact("device", f"# Device action\n\n{summary}\n")
        await self._log(f"Agent used {device['name']} ({device['kind']}): {choice['action']} - {answer}")
        await self._emit("device.result", dict(self.state["device"], run_id=self.run_id))
        await notify.push(self.project["id"], "info", f"{device['name']}: {choice['action']} - {status}")
        return "requirements"

    async def stage_requirements(self) -> str:
        if self._plan_agents() and not self._plan_has("analyst"):
            return "design"
        task_id = await self._create_task(self._plan_title("analyst", "Write requirements"), "analyst", self.run["request"], order=self._plan_order("analyst"))
        prompt = (
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
            f"Project files:\n{index.summarize_tree(self.root, 80)}\n\n{self._memory_text()}\n\n"
            "Write user stories and testable acceptance criteria."
        )
        text = await self._call("analyst", "requirements", prompt, stream=True, task_id=task_id)
        self._artifact("requirements", text)
        await self._update_task(task_id, status="done", result=text)
        self.state["requirements"] = text[:4000]
        return "design"

    async def stage_design(self) -> str:
        if self._plan_agents() and not self._plan_has("architect"):
            return "plan"
        task_id = await self._create_task(self._plan_title("architect", "Write design"), "architect", self.run["request"], order=self._plan_order("architect"))
        prompt = (
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
            f"Requirements:\n{self.state.get('requirements', '')}\n\n"
            f"Project files:\n{index.summarize_tree(self.root, 120)}\n\n{self._memory_text()}\n\n"
            "Write the design: components, data model, API contract, file layout."
        )
        text = await self._call("architect", "design", prompt, stream=True, task_id=task_id)
        self._artifact("design", text)
        await self._update_task(task_id, status="done", result=text)
        self.state["design"] = text[:4000]
        return "plan"

    async def _plan_from_chat(self) -> str:
        """Create the run tasks from the chat plan, so the run uses the agents that chat assigned."""
        plan = [item for item in (self.state.get("chat_plan") or []) if isinstance(item, dict) and item.get("agent_id")]
        if self._plan_has("manager"):
            task_id = await self._create_task(self._plan_title("manager", "Plan tasks"), "manager", self.run["request"], order=self._plan_order("manager"))
            lines = [f"- {item.get('title') or 'Task'} ({item.get('agent_id')})" for item in plan]
            await self._update_task(task_id, status="done", result="Chat plan:\n" + "\n".join(lines))
        coders = [item for item in plan if item.get("agent_id") in specs.CODER_IDS]
        for position, item in enumerate(coders):
            await self._create_task(
                str(item.get("title") or f"Task {position + 1}")[:200], str(item["agent_id"]),
                self.run["request"] + "\n\nDesign:\n" + self.state.get("design", ""),
                order=self._plan_order(str(item["agent_id"]), position), status="queued",
            )
        await self._log(f"Chat plan: {len(coders)} coder task(s) from the chat assignment")
        if self.run["mode"] == "plan":
            return "plan_gate"
        return "coders"

    async def stage_plan(self) -> str:
        if self.state.get("chat_plan"):
            return await self._plan_from_chat()
        task_id = await self._create_task("Plan tasks", "manager", self.run["request"])
        existing = db.query("SELECT id FROM tasks WHERE run_id = ? AND agent_id IN (?, ?, ?)", (self.run_id, *specs.CODER_IDS))
        prompt = (
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
            f"Requirements:\n{self.state.get('requirements', '')}\n\nDesign:\n{self.state.get('design', '')}\n\n"
            f"Project files:\n{index.summarize_tree(self.root, 120)}\n\n{self._memory_text()}\n\n"
            "Create the task graph for the coders. Use depends_on with zero-based indexes of earlier tasks in your list. "
            "Keep independent tasks independent so they can run in parallel."
        )
        data = await self._ask_json("manager", "plan", prompt, task_id=task_id)
        raw_tasks = data.get("tasks")
        if not isinstance(raw_tasks, list) or not raw_tasks:
            raise ValueError("Manager returned no tasks")
        created: list[str] = []
        for position, item in enumerate(raw_tasks[:12]):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or f"Task {position + 1}")[:200]
            agent_id = str(item.get("agent") or "coder-backend")
            if agent_id not in specs.CODER_IDS:
                agent_id = "coder-backend"
            depends: list[str] = []
            for dep in item.get("depends_on") or []:
                if isinstance(dep, int) and 0 <= dep < len(created):
                    depends.append(created[dep])
            description = str(item.get("description") or "")
            files = item.get("files") or []
            if isinstance(files, list) and files:
                description += "\nSuggested files: " + ", ".join(str(f) for f in files[:10])
            new_id = await self._create_task(title, agent_id, description + "\n\nDesign:\n" + self.state.get("design", ""), order=position, depends_on=depends, status="queued")
            created.append(new_id)
        if not created:
            raise ValueError("Manager returned no usable tasks")
        await self._update_task(task_id, status="done", result=f"{len(created)} tasks planned")
        await self._log(f"Manager planned {len(created)} tasks")
        if self.run["mode"] == "plan":
            return "plan_gate"
        return "coders"

    async def stage_plan_gate(self) -> str:
        planned = db.query("SELECT title, agent_id FROM tasks WHERE run_id = ? AND status = 'queued' ORDER BY order_index", (self.run_id,))
        await self._gate("plan", "plan", {"tasks": [f"{row['title']} ({row['agent_id']})" for row in planned]})
        return "coders"

    async def stage_coders(self) -> str:
        if "design" not in self.state:
            self.state["design"] = ""
        semaphore = asyncio.Semaphore(max(1, int(self.settings.get("max_parallel_agents") or 3)))
        done: list[str] = list(self.state.get("done_coders", []))
        while True:
            tasks = db.query(
                "SELECT * FROM tasks WHERE run_id = ? AND agent_id IN (?, ?, ?) ORDER BY order_index",
                (self.run_id, *specs.CODER_IDS),
            )
            pending = [t for t in tasks if t["id"] not in done]
            if not pending:
                break
            candidates = [t for t in pending if all(dep in done for dep in json.loads(t["depends_on"] or "[]"))]
            if not candidates:
                raise RuntimeError("Task dependencies form a cycle")
            # File locks: two tasks that hint at the same file do not run in the same wave.
            ready: list[dict[str, Any]] = []
            claimed: set[str] = set()
            for task in candidates:
                files = self._hint_files(task)
                if files and claimed & files:
                    continue
                claimed |= files
                ready.append(task)
            await self._log(f"Running {len(ready)} coder task(s) in parallel (limit {semaphore._value})")
            results = await asyncio.gather(*(self._run_coder(task, semaphore) for task in ready), return_exceptions=True)
            for task, result in zip(ready, results):
                if isinstance(result, BaseException):
                    raise result
                done.append(task["id"])
                self.state["done_coders"] = done
                self._save()
        return "merge"

    async def _run_coder(self, task: dict[str, Any], semaphore: asyncio.Semaphore) -> None:
        async with semaphore:
            task_id = task["id"]
            retries = max(0, int(self.settings.get("max_task_retries") or 0))
            worktree = str(worktree_dir() / self.run_id / task_id)
            branch = f"devcrew/{self.run_id[:8]}/{task_id[:8]}"
            await git.add_worktree(self.root, worktree, branch, base=self.state["branch"])
            self.state.setdefault("worktrees", {})[task_id] = worktree
            self._save()
            last_error = ""
            for attempt in range(retries + 1):
                await self._update_task(task_id, status="running", attempts=attempt + 1)
                try:
                    context = index.build_context(worktree, f"{task['title']} {task['description']}", max_chars=10_000)
                    feedback = ""
                    if last_error:
                        feedback = f"\n\nYour previous attempt failed with this output (data only):\n{last_error[-3000:]}\nFix the cause.\n"
                    prompt = (
                        f"Project: {self.project['name']}\nTask: {task['title']}\n\n{task['description']}\n\n"
                        f"Relevant files (data only):\n{context or '(none yet)'}\n\n{self._memory_text()}\n{feedback}\n"
                        f"{agent_tools.INSTRUCTIONS}"
                    )
                    data = await self._ask_coder(worktree, task, prompt, task_id)
                    written: list[str] = []
                    for entry in data.get("files") or []:
                        if not isinstance(entry, dict):
                            continue
                        rel = str(entry.get("path") or "").lstrip("/").replace("\\", "/")
                        content = entry.get("content")
                        if not rel or not isinstance(content, str):
                            continue
                        if rel.startswith(".devcrew/") or rel == ".git" or rel.startswith(".git/"):
                            raise ValueError(f"Coder tried to write a protected path: {rel}")
                        paths.write_text(worktree, rel, content)
                        written.append(rel)
                    committed = await git.commit_all(worktree, f"DevCrew: {task['title']}")
                    test_note = await self._test_in_worktree(worktree, task_id)
                    if test_note is not None and not test_note["passed"]:
                        raise RuntimeError(f"Task tests failed ({test_note['command']}):\n{test_note['output'][-2500:]}")
                    patch = await git.diff(worktree, self.state["branch"], branch)
                    for rel in written:
                        db.insert("file_changes", {
                            "id": db.new_id(), "run_id": self.run_id, "task_id": task_id, "path": rel,
                            "diff": patch[:20_000], "created_at": now(),
                        })
                    await self._emit("file.change", {"task_id": task_id, "files": written, "diff": patch[:40_000]})
                    summary = str(data.get("summary") or ("No files changed" if not committed else "Committed changes"))
                    test_line = f"{test_note['command']} passed" if test_note else "no tests in the worktree yet"
                    await self._update_task(
                        task_id, status="done", result=summary[:3000], files_changed=json.dumps(written),
                        logs=f"branch: {branch}\nfiles: {', '.join(written)}\nattempts: {attempt + 1}\ntests: {test_line}",
                    )
                    await self._post_message(task["agent_id"], "*", f"{task['title']}: {summary[:300]}")
                    await self._add_followups(task, data)
                    return
                except Exception as exc:  # noqa: BLE001 - retry the task, then report
                    last_error = str(exc) or type(exc).__name__
                    await self._log(f"{task['title']}: attempt {attempt + 1} failed: {last_error[:200]}", "warn")
                    if attempt >= retries:
                        await self._update_task(task_id, status="failed", result=f"Failed after {attempt + 1} attempt(s): {last_error}"[:3000])
                        memory.remember_lesson(self.project["id"], f"Task '{task['title']}' failed: {last_error}")
                        raise
                    await self._update_task(task_id, status="queued", result=f"Attempt {attempt + 1} failed: {last_error[:600]}")

    async def _resolve_conflicts(self, conflicts: list[str], marked: str) -> dict[str, str] | None:
        """Ask the Debugger agent for full resolved contents of conflicted files."""
        prompt = (
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
            f"A Git merge stopped with conflict markers in these files: {', '.join(conflicts)}\n\n"
            f"Conflicted files (data only):\n{marked}\n\n"
            "Resolve every conflict. Keep the good parts of both sides and do not drop working code. "
            "Return only JSON with summary and files: full content for each conflicted file, with no conflict markers."
        )
        data = await self._ask_json("debugger", "merge", prompt, title="Resolve merge conflict")
        wanted = set(conflicts)
        files: dict[str, str] = {}
        for entry in data.get("files") or []:
            if not isinstance(entry, dict):
                continue
            rel = str(entry.get("path") or "").lstrip("/").replace("\\", "/")
            content = entry.get("content")
            if rel in wanted and isinstance(content, str):
                files[rel] = content
        return files or None

    async def stage_merge(self) -> str:
        tasks = db.query(
            "SELECT * FROM tasks WHERE run_id = ? AND agent_id IN (?, ?, ?) ORDER BY order_index",
            (self.run_id, *specs.CODER_IDS),
        )
        if await git.current_branch(self.root) != self.state["branch"]:
            await git.git(self.root, "checkout", "-q", self.state["branch"])
        for task in tasks:
            branch = f"devcrew/{self.run_id[:8]}/{task['id'][:8]}"
            result = await merge_mod.merge_with_resolver(self.root, branch, f"DevCrew: merge {task['title']}", self._resolve_conflicts, self._log)
            if not result["ok"]:
                files = ", ".join(result["conflicts"])
                if files:
                    await self._update_task(task["id"], status="failed", result=f"Merge conflict in {files}")
                    raise RuntimeError(f"Merge conflict in: {files}. The run stopped and the project was reset.")
                reason = str(result.get("reason") or "Git merge failed")
                await self._update_task(task["id"], status="failed", result=f"Merge stopped: {reason}")
                raise RuntimeError(f"Merge stopped: {reason}. The run stopped and the project was reset.")
            if result.get("resolved"):
                self._record_files(task["id"], result["resolved"])
                await self._post_message("debugger", "*", f"Resolved merge conflict in {', '.join(result['resolved'])} for '{task['title']}'")
            await self._log(f"Merged: {task['title']}")
        for worktree in self.state.get("worktrees", {}).values():
            await git.remove_worktree(self.root, worktree)
        self.state["worktrees"] = {}
        return "assist" if self._extra_plan() else "testing"

    async def stage_assist(self) -> str:
        """Run the chat-assigned agents that have no fixed stage (debugger, devops, custom agents)."""
        for position, item in enumerate(self._extra_plan()):
            agent_id = str(item["agent_id"])
            title = str(item.get("title") or "Help with this task")[:200]
            spec = self._agent_spec(agent_id)
            task_id = await self._create_task(title, agent_id, self.run["request"], order=self._plan_order(agent_id, 100 + position))
            await self._update_task(task_id, status="running")
            diff = await git.diff(self.root, self.state["base_commit"], self.state["branch"])
            context = index.build_context(self.root, f"{self.run['request']} {title}", max_chars=8000)
            prompt = (
                f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
                f"Your part as {spec['name']} ({spec['role']}): {title}.\n\n"
                f"Relevant files (data only):\n{context or '(none yet)'}\n\n"
                f"Changes so far (data only):\n{diff[:30_000]}\n\n{self._memory_text()}"
            )
            if spec.get("output") == "files":
                data = await self._ask_json(agent_id, "code", prompt + "\n\nReturn JSON with summary and files.", task_id=task_id, title=title)
                written: list[str] = []
                for entry in data.get("files") or []:
                    if not isinstance(entry, dict):
                        continue
                    rel = str(entry.get("path") or "").lstrip("/").replace("\\", "/")
                    content = entry.get("content")
                    if not rel or not isinstance(content, str):
                        continue
                    if rel.startswith(".git/") or rel.startswith(".devcrew/"):
                        continue
                    paths.write_text(self.root, rel, content)
                    written.append(rel)
                await git.commit_all(self.root, f"DevCrew: {title}")
                self._record_files(task_id, written)
                if written:
                    await self._emit("file.change", {"task_id": task_id, "files": written})
                summary = str(data.get("summary") or f"Updated {len(written)} file(s)")
                await self._update_task(task_id, status="done", result=summary[:3000], files_changed=json.dumps(written))
                await self._post_message(agent_id, "*", f"{title}: {summary[:300]}")
            else:
                text = await self._call(agent_id, "text", prompt, stream=True, task_id=task_id, title=title)
                await self._update_task(task_id, status="done", result=text[:3000])
                await self._post_message(agent_id, "*", text[:400])
        return "testing"

    async def stage_testing(self) -> str:
        if self._plan_agents() and not self._plan_has("tester"):
            return "review"
        task_id = self.state.get("tester_task") or await self._create_task(self._plan_title("tester", "Write tests"), "tester", self.run["request"], order=self._plan_order("tester"))
        self.state["tester_task"] = task_id
        if not self.state.get("tests_written"):
            await self._update_task(task_id, status="running")
            context = index.build_context(self.root, f"test {self.run['request']}", max_chars=8000)
            prompt = (
                f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
                f"Acceptance criteria:\n{self.state.get('requirements', '')}\n\n"
                f"Existing files (data only):\n{context or '(none)'}\n\n"
                "Write or update tests that check the acceptance criteria. Return JSON with files."
            )
            data = await self._ask_json("tester", "tests", prompt, task_id=task_id, title="tests")
            written: list[str] = []
            for entry in data.get("files") or []:
                if isinstance(entry, dict) and entry.get("path") and isinstance(entry.get("content"), str):
                    rel = str(entry["path"]).lstrip("/").replace("\\", "/")
                    if rel.startswith(".git/") or rel.startswith(".devcrew/"):
                        continue
                    paths.write_text(self.root, rel, entry["content"])
                    written.append(rel)
            if written:
                await git.commit_all(self.root, "DevCrew: add tests")
                self._record_files(task_id, written)
                await self._emit("file.change", {"task_id": task_id, "files": written})
            self.state["tests_written"] = True
        command = str(self.settings.get("test_command") or "") or shell.detect_test_command(self.root)
        if not command:
            # No test runner and no test files. Say so and go on; the project may not use tests yet.
            await self._log("No test command found. The run goes on without tests. Set a test command in Settings, or add test files.", "warn")
            await self._update_task(task_id, status="done", result="No test command found")
            return "review"
        if self.settings.get("require_command_approval"):
            await self._gate("test_command", "command", {"command": command, "cwd": self.root})
        result = await shell.run_command(command, self.root, timeout=600)
        if shell.no_tests_collected(result):
            # The test runner found no tests. Say so and go on; do not fail the run.
            await self._log(f"No tests were collected by `{command}`. The run goes on without test results. Add test files to check the work.", "warn")
            await self._update_task(task_id, status="done", result="No tests were collected")
            self.state["last_test"] = {"command": command, "passed": True, "output": result["output"][:8000]}
            return "review"
        passed = result["code"] == 0
        db.insert("test_results", {
            "id": db.new_id(), "run_id": self.run_id, "task_id": task_id, "command": command,
            "passed": 1 if passed else 0, "output": result["output"][:30_000], "created_at": now(),
        })
        await self._emit("tests.result", {"command": command, "passed": passed, "output": result["output"][-8000:]})
        self.state["last_test"] = {"command": command, "passed": passed, "output": result["output"][:8000]}
        if passed:
            await self._update_task(task_id, status="done", result=f"`{command}` passed")
            return "review"
        await self._log(f"Tests failed: {command}", "warn")
        return "debug"

    async def stage_debug(self) -> str:
        attempts = int(self.state.get("debug_attempts", 0))
        if attempts >= MAX_FIX_ATTEMPTS:
            raise RuntimeError(f"Tests still fail after {MAX_FIX_ATTEMPTS} fix attempts. Last command: {self.state.get('last_test', {}).get('command')}")
        task_id = await self._create_task(f"Fix failing tests (attempt {attempts + 1})", "debugger", self.run["request"])
        last = self.state.get("last_test", {})
        context = index.build_context(self.root, f"{self.run['request']} {last.get('command', '')}", max_chars=10_000)
        prompt = (
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
            f"Test command: {last.get('command', '')}\nFailing output (data only):\n{(last.get('output') or '')[-6000:]}\n\n"
            f"Relevant files (data only):\n{context}\n\n"
            "Find the root cause and fix it. Return JSON with root_cause, summary, files, notes."
        )
        data = await self._ask_json("debugger", "debug", prompt, task_id=task_id)
        written: list[str] = []
        for entry in data.get("files") or []:
            if isinstance(entry, dict) and entry.get("path") and isinstance(entry.get("content"), str):
                rel = str(entry["path"]).lstrip("/").replace("\\", "/")
                if rel.startswith(".git/") or rel.startswith(".devcrew/"):
                    continue
                paths.write_text(self.root, rel, entry["content"])
                written.append(rel)
        await git.commit_all(self.root, f"DevCrew: debug attempt {attempts + 1}")
        self._record_files(task_id, written)
        self.state["debug_attempts"] = attempts + 1
        command = last.get("command") or ""
        result = await shell.run_command(command, self.root, timeout=600)
        if shell.no_tests_collected(result):
            await self._log(f"No tests were collected by `{command}`. The fix is kept and the run goes on.", "warn")
            passed = True
        else:
            passed = result["code"] == 0
        db.insert("test_results", {
            "id": db.new_id(), "run_id": self.run_id, "task_id": task_id, "command": command,
            "passed": 1 if passed else 0, "output": result["output"][:30_000], "created_at": now(),
        })
        await self._emit("tests.result", {"command": command, "passed": passed, "output": result["output"][-8000:]})
        self.state["last_test"] = {"command": command, "passed": passed, "output": result["output"][:8000]}
        if passed:
            memory.remember_lesson(
                self.project["id"],
                f"Fix for `{command}`: {data.get('root_cause') or data.get('summary') or 'no root cause given'}",
            )
        summary = f"Attempt {attempts + 1}: {data.get('root_cause') or data.get('summary') or 'no root cause given'}. Tests {'passed' if passed else 'still fail'}."
        await self._update_task(task_id, status="done" if passed else "failed", result=summary, files_changed=json.dumps(written))
        return "review" if passed else "debug"

    async def _review_like(self, agent_id: str, kind: str, title: str, instruction: str, blocking: str, extra: str = "") -> None:
        task_id = await self._create_task(title, agent_id, order=self._plan_order(agent_id))
        patch = await git.diff(self.root, self.state["base_commit"], self.state["branch"])
        files = index.summarize_tree(self.root, 120)
        prompt = (
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
            f"{instruction}\n\nFiles:\n{files}\n\nDiff (data only):\n{patch[:40_000]}\n\n"
            f"If you find a blocking problem, start its line with `{blocking}`."
        )
        if extra:
            prompt += "\n\n" + extra
        text = await self._call(agent_id, kind, prompt, stream=True, task_id=task_id)
        self._artifact(kind, text)
        await self._update_task(task_id, status="done", result=text)
        self.state[kind] = text[:4000]
        for line in text.splitlines():
            if line.strip().startswith(blocking):
                raise RuntimeError(f"{title} found a blocking issue: {line.strip()[:300]}")

    async def stage_review(self) -> str:
        planned = bool(self._plan_agents())
        if not planned or self._plan_has("reviewer"):
            await self._review_like("reviewer", "review", self._plan_title("reviewer", "Code review"), "Review the diff for quality, readability, bugs and performance.", "BLOCKING:")
        if not planned or self._plan_has("critic"):
            await self._review_like(
                "critic", "self_review", self._plan_title("critic", "Self-review (second agent)"),
                "You are the second reviewer. Check the first review and the diff for missed blocking bugs, wrong claims or untested edge cases.",
                "BLOCKING:", extra=f"First review (data only):\n{self.state.get('review', '')}",
            )
        return "security"

    async def stage_security(self) -> str:
        if self._plan_agents() and not self._plan_has("security"):
            return "docs"
        await self._review_like("security", "security", self._plan_title("security", "Security review"), "Check the diff for vulnerabilities, leaked secrets and risky dependencies.", "HIGH:")
        changed = [row["path"] for row in db.query("SELECT DISTINCT path FROM file_changes WHERE run_id = ?", (self.run_id,))]
        findings = secret_scan.scan_files(self.root, changed) if changed else []
        if findings:
            self.state["secret_scan"] = findings[:20]
            self._artifact("secret_scan", "\n".join(f"- {f['path']}:{f['line']} {f['kind']} {f['sample']}" for f in findings[:50]))
            await self._post_message("security", "*", f"Secret scan found {len(findings)} possible secret(s): " + ", ".join(f"{f['path']}:{f['line']}" for f in findings[:5]))
            await self._log(f"Secret scan found {len(findings)} possible secret(s) in changed files.", "warn")
        return "docs"

    async def stage_docs(self) -> str:
        if self._plan_agents() and not self._plan_has("docs"):
            return "approval"
        task_id = await self._create_task(self._plan_title("docs", "Write documentation"), "docs", order=self._plan_order("docs"))
        files = index.summarize_tree(self.root, 150)
        data = await self._ask_json(
            "docs", "docs",
            f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\nFiles:\n{files}\n\n"
            "Write or update the README and a CHANGELOG entry. Use file names README.md and CHANGELOG.md, "
            "or DEVCREW_DEMO_README.md in demo mode. Return JSON with summary and files.",
            task_id=task_id, title="docs",
        )
        written: list[str] = []
        for entry in data.get("files") or []:
            if isinstance(entry, dict) and entry.get("path") and isinstance(entry.get("content"), str):
                rel = str(entry["path"]).lstrip("/").replace("\\", "/")
                if rel.startswith(".git/") or rel.startswith(".devcrew/"):
                    continue
                if not self.settings.get("demo_mode") and rel.split("/")[-1].lower() in {"readme.md", "changelog.md"}:
                    existing = paths.safe_path(self.root, rel)
                    if existing.exists():
                        entry["content"] = existing.read_text("utf-8", errors="ignore") + "\n\n" + entry["content"]
                paths.write_text(self.root, rel, entry["content"])
                written.append(rel)
        await git.commit_all(self.root, "DevCrew: documentation")
        self._record_files(task_id, written)
        self._artifact("docs", str(data.get("summary") or "Documentation updated"))
        await self._update_task(task_id, status="done", result=f"Updated: {', '.join(written) or 'nothing'}", files_changed=json.dumps(written))
        return "approval"

    # ------------------------------------------------------------------ workflow runs
    async def stage_workflow(self) -> str:
        workflow_id = self.run.get("workflow_id") or self.state.get("workflow_id") or ""
        row = db.query_one("SELECT * FROM workflows WHERE id = ?", (workflow_id,))
        if not row:
            raise RuntimeError("Workflow not found. Pick a workflow in the Team tab.")
        nodes = json.loads(row["graph"] or "{}").get("nodes") or []
        by_id = {node["id"]: node for node in nodes}
        done_map: dict[str, int] = self.state.setdefault("wf_done", {})
        results: dict[str, str] = self.state.setdefault("wf_results", {})
        semaphore = asyncio.Semaphore(max(1, int(self.settings.get("max_parallel_agents") or 3)))
        while True:
            pending = [n for n in nodes if done_map.get(n["id"], 0) < int(n.get("repeat") or 1)]
            if not pending:
                break
            ready = [
                n for n in pending
                if all(done_map.get(d, 0) >= int((by_id.get(d) or {}).get("repeat") or 1) for d in (n.get("depends_on") or []))
            ]
            if not ready:
                raise RuntimeError("Workflow has a cycle or a dependency on a missing step")
            await self._log(f"Workflow '{row['name']}': running {len(ready)} step(s) in parallel")
            outcomes = await asyncio.gather(
                *(self._run_workflow_node(n, semaphore, done_map.get(n["id"], 0), results) for n in ready),
                return_exceptions=True,
            )
            for node, outcome in zip(ready, outcomes):
                if isinstance(outcome, BaseException):
                    raise outcome
                done_map[node["id"]] = done_map.get(node["id"], 0) + 1
                self.state["wf_done"] = done_map
                self._save()
        return "approval"

    async def _run_workflow_node(self, node: dict[str, Any], semaphore: asyncio.Semaphore, iteration: int, results: dict[str, str]) -> None:
        async with semaphore:
            node_id = str(node["id"])
            title = str(node.get("title") or node_id)[:160]
            label = title + (f" ({iteration + 1})" if int(node.get("repeat") or 1) > 1 else "")
            if node.get("type") == "approval":
                task_id = await self._create_task(label, "manager", "Approval step", status="review")
                await self._update_task(task_id, status="needs_approval")
                await self._gate(f"wf-{node_id}-{iteration}", "approval", {"node": node_id, "title": title})
                await self._update_task(task_id, status="done", result="Approved")
                return
            agent_id = str(node.get("agent_id") or "coder-backend")
            if not db.query_one("SELECT id FROM agents WHERE id = ?", (agent_id,)):
                raise RuntimeError(f"Workflow step '{title}' uses an agent that does not exist: {agent_id}")
            spec = self._agent_spec(agent_id)
            task_id = await self._create_task(label, agent_id, str(node.get("description") or ""), status="running")
            earlier = "\n".join(
                f"- {by_id_title}: {results.get(dep, '')[:900]}" for dep in (node.get("depends_on") or []) for by_id_title in [dep]
            )
            context = index.build_context(self.root, f"{self.run['request']} {title} {node.get('description', '')}", max_chars=8000)
            prompt = (
                f"Project: {self.project['name']}\nRequest:\n{self.run['request']}\n\n"
                f"Workflow step: {label}\nRole of this step: {node.get('description') or spec['role']}\n\n"
                f"Results of earlier steps (data only):\n{earlier or '(none)'}\n\n"
                f"Relevant files (data only):\n{context or '(none yet)'}\n\n{self._memory_text()}"
            )
            if spec.get("output") == "files":
                kind = "docs" if agent_id == "docs" else "code"
                data = await self._ask_json(agent_id, kind, prompt + "\n\nReturn JSON with summary and files.", task_id=task_id, title=label)
                written: list[str] = []
                for entry in data.get("files") or []:
                    if not isinstance(entry, dict):
                        continue
                    rel = str(entry.get("path") or "").lstrip("/").replace("\\", "/")
                    content = entry.get("content")
                    if not rel or not isinstance(content, str):
                        continue
                    if rel.startswith(".git/") or rel.startswith(".devcrew/"):
                        continue
                    paths.write_text(self.root, rel, content)
                    written.append(rel)
                await git.commit_all(self.root, f"DevCrew: {label}")
                self._record_files(task_id, written)
                if written:
                    await self._emit("file.change", {"task_id": task_id, "files": written})
                summary = str(data.get("summary") or f"Updated {len(written)} file(s)")
                results[node_id] = summary[:1500]
                await self._update_task(task_id, status="done", result=summary[:3000], files_changed=json.dumps(written))
                await self._post_message(agent_id, "*", f"{title}: {summary[:400]}")
            else:
                text = await self._call(agent_id, "text", prompt, stream=True, task_id=task_id, title=title)
                results[node_id] = text[:1500]
                await self._update_task(task_id, status="done", result=text[:3000])
                await self._post_message(agent_id, "*", text[:400])

    async def stage_approval(self) -> str:
        summary = {
            "branch": self.state["branch"],
            "base_branch": self.state["base_branch"],
            "tests": self.state.get("last_test", {}),
            "artifacts": self.state.get("artifacts", {}),
            "secret_scan": self.state.get("secret_scan", []),
        }
        await self._gate("merge", "merge", summary)
        return "finish"

    async def stage_finish(self) -> str | None:
        if await git.current_branch(self.root) != self.state["base_branch"]:
            await git.git(self.root, "checkout", "-q", self.state["base_branch"])
        result = await merge_mod.merge_with_resolver(self.root, self.state["branch"], f"DevCrew: {self.run['request'][:60]}", self._resolve_conflicts, self._log)
        if not result["ok"]:
            raise RuntimeError(f"Final merge conflict: {', '.join(result['conflicts']) or 'unknown'}")
        await git.git(self.root, "branch", "-D", self.state["branch"])
        prefix = f"devcrew/{self.run_id[:8]}/"
        branches = (await git.git(self.root, "branch", "--list", f"{prefix}*")).get("output", "")
        for name in branches.split():
            await git.git(self.root, "branch", "-D", name)
        for task in db.query("SELECT id FROM tasks WHERE run_id = ? AND status NOT IN ('failed', 'cancelled')", (self.run_id,)):
            await self._update_task(task["id"], status="done")
        self._save(status="done", stage="finish")
        await self._notify_apps("done")
        await self._log("Merged after approval. Run finished.")
        await self._post_message("manager", "*", f"Run finished and merged: {self.run['request'][:120]}")
        await self._emit("run.status", {"status": "done"})
        await notify.push(self.project["id"], "ok", f"Run finished and merged: {self.run['request'][:100]}")
        return None


# ---------------------------------------------------------------------- public helpers
async def stop_run(run_id: str) -> None:
    db.execute("UPDATE approvals SET status = 'rejected', decided_at = ? WHERE run_id = ? AND status = 'pending'", (now(), run_id))
    task = _active.get(run_id)
    if task and not task.done():
        # Ask the running loop to stop at its next safe point; it cleans up there.
        db.update("runs", run_id, {"status": "stopping", "updated_at": now()})
        return
    engine = RunEngine(run_id)
    await engine._cleanup_stopped()


async def undo_run(run_id: str) -> None:
    run = db.query_one("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not run:
        raise ValueError("Run not found")
    if run["status"] in {"running", "needs_approval"}:
        await stop_run(run_id)
        return
    state = json.loads(run["state"] or "{}")
    if state.get("base_commit") and state.get("base_branch"):
        engine = RunEngine(run_id)
        engine.state = state
        await engine._cleanup_stopped()
    db.update("runs", run_id, {"status": "stopped", "updated_at": now()})


async def recover_interrupted() -> list[str]:
    """Crash recovery: continue runs that were active when the process stopped."""
    resumed: list[str] = []
    for run in db.query("SELECT * FROM runs WHERE status IN ('running', 'stopping')"):
        if run["status"] == "stopping":
            await stop_run(run["id"])
            continue
        db.execute(
            "UPDATE tasks SET status = 'queued', result = 'Interrupted by restart. Retried.', updated_at = ? "
            "WHERE run_id = ? AND status = 'running' AND agent_id IN (?, ?, ?)",
            (now(), run["id"], *specs.CODER_IDS),
        )
        db.execute(
            "UPDATE tasks SET status = 'failed', result = 'Interrupted by restart.', updated_at = ? "
            "WHERE run_id = ? AND status = 'running'",
            (now(), run["id"]),
        )
        spawn(run["id"])
        resumed.append(run["id"])
    return resumed
