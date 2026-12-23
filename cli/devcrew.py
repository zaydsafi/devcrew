#!/usr/bin/env python3
"""DevCrew command-line tool. Talks to a running DevCrew server. Uses only the standard library.

Examples:
  python cli/devcrew.py projects
  python cli/devcrew.py open /path/to/project
  python cli/devcrew.py run <project_id> "Add a health check endpoint with a test" --mode act
  python cli/devcrew.py workflow <project_id> <workflow_id> "Add a health check endpoint" --mode autonomous
  python cli/devcrew.py watch <run_id>        # follow until it needs approval or finishes
  python cli/devcrew.py approve <run_id>      # approve every pending request of the run
  python cli/devcrew.py reject <run_id>
  python cli/devcrew.py stop <run_id> | stop-all | undo <run_id>
  python cli/devcrew.py usage
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("DEVCREW_URL", "http://127.0.0.1:8000").rstrip("/")
TOKEN = os.environ.get("DEVCREW_TOKEN", "")


def call(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode()
            return json.loads(text) if text else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()
        try:
            detail = json.loads(detail).get("detail", detail)
        except Exception:
            pass
        print(f"Error {exc.code}: {detail}", file=sys.stderr)
        raise SystemExit(1) from None
    except urllib.error.URLError as exc:
        print(f"Cannot reach DevCrew at {BASE}: {exc.reason}. Start it with scripts/start.sh.", file=sys.stderr)
        raise SystemExit(1) from None


def _color(text: str, code: str) -> str:
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return text
    return f"\033[{code}m{text}\033[0m"


def _task_color(status: str) -> str:
    if status in ("running", "testing", "review"):
        return "33"  # yellow
    if status == "failed":
        return "31"  # red
    if status == "done":
        return "32"  # green
    if status in ("queued", "cancelled"):
        return "90"  # gray
    return "0"


def show_run(run: dict) -> None:
    print(f"run {run['id']}  status={run['status']}  stage={run.get('stage', '')}  tokens={run.get('tokens', 0)}  cost=${run.get('cost', 0):.4f}")
    if run.get("error"):
        print(f"  error: {run['error']}")
    for task in run.get("tasks", []):
        status = _color(f"{task['status']:>10}", _task_color(task['status']))
        print(f"  [{status}] {task['agent_id']:<16} {task['title']}")
    for approval in run.get("approvals", []):
        if approval["status"] == "pending":
            print(f"  waiting for your {approval['kind']} approval: {json.dumps(approval.get('payload', {}))[:200]}")
    for test in run.get("tests", [])[-1:]:
        print(f"  last test: {'PASS' if test['passed'] else 'FAIL'} {test['command']}")


def wait_for(run_id: str, timeout: int = 3600) -> dict:
    started = time.time()
    seen = set()
    while time.time() - started < timeout:
        run = call("GET", f"/api/runs/{run_id}")
        for task in run.get("tasks", []):
            if task["id"] not in seen:
                seen.add(task["id"])
                print(f"  task: {task['title']} ({task['agent_id']})")
        if run["status"] in ("needs_approval", "done", "failed", "stopped", "paused"):
            return run
        time.sleep(1.0)
    print("Timed out waiting for the run.", file=sys.stderr)
    return call("GET", f"/api/runs/{run_id}")


def main() -> None:
    global BASE, TOKEN
    parser = argparse.ArgumentParser(prog="devcrew", description="DevCrew command-line tool")
    parser.add_argument("--url", default=BASE, help="DevCrew server URL (default: env DEVCREW_URL or http://127.0.0.1:8000)")
    parser.add_argument("--token", default=TOKEN, help="Session token for a server with logins (default: env DEVCREW_TOKEN)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health")
    sub.add_parser("projects")

    p = sub.add_parser("open")
    p.add_argument("path")

    p = sub.add_parser("clone")
    p.add_argument("url")
    p.add_argument("parent_dir")

    p = sub.add_parser("run")
    p.add_argument("project_id")
    p.add_argument("request")
    p.add_argument("--mode", default="act", choices=["ask", "plan", "act", "autonomous"])
    p.add_argument("--watch", action="store_true")

    p = sub.add_parser("workflow")
    p.add_argument("project_id")
    p.add_argument("workflow_id")
    p.add_argument("request")
    p.add_argument("--watch", action="store_true")

    for name in ("status", "watch", "approve", "reject", "stop", "undo", "events"):
        p = sub.add_parser(name)
        p.add_argument("run_id")

    sub.add_parser("stop-all")
    sub.add_parser("usage")
    sub.add_parser("workflows")

    p = sub.add_parser("login")
    p.add_argument("username")
    p.add_argument("password")

    args = parser.parse_args()
    BASE = args.url.rstrip("/")
    TOKEN = args.token or ""

    if args.command == "login":
        result = call("POST", "/api/auth/login", {"username": args.username, "password": args.password})
        print("Logged in as " + result["user"]["username"] + " (" + result["user"]["role"] + ")")
        print("Token (save it as DEVCREW_TOKEN): " + result["token"])
    elif args.command == "health":
        print(json.dumps(call("GET", "/api/health")))
    elif args.command == "projects":
        for project in call("GET", "/api/projects"):
            print(f"{project['id']}  {project['name']}  {project['path']}")
    elif args.command == "open":
        project = call("POST", "/api/projects/open", {"path": args.path})
        print(f"opened {project['id']}  {project['name']}")
    elif args.command == "clone":
        project = call("POST", "/api/projects/clone", {"url": args.url, "parent_dir": args.parent_dir})
        print(f"cloned {project['id']}  {project['name']}")
    elif args.command == "run":
        run = call("POST", "/api/runs", {"project_id": args.project_id, "request": args.request, "mode": args.mode})
        print(f"started run {run['id']} (mode {args.mode})")
        if args.watch:
            show_run(wait_for(run["id"]))
    elif args.command == "workflow":
        run = call("POST", "/api/runs", {"project_id": args.project_id, "workflow_id": args.workflow_id, "request": args.request, "mode": "workflow"})
        print(f"started workflow run {run['id']}")
        if args.watch:
            show_run(wait_for(run["id"]))
    elif args.command == "status":
        show_run(call("GET", f"/api/runs/{args.run_id}"))
    elif args.command == "watch":
        show_run(wait_for(args.run_id))
    elif args.command in ("approve", "reject"):
        pending = [a for a in call("GET", "/api/approvals?status=pending") if a["run_id"] == args.run_id]
        if not pending:
            print("No pending approval for this run.", file=sys.stderr)
            raise SystemExit(1)
        for approval in pending:
            call("POST", f"/api/approvals/{approval['id']}/decide", {"decision": args.command})
            print(f"{args.command}d {approval['kind']}")
        print(f"new status: {call('GET', f'/api/runs/{args.run_id}')['status']}")
    elif args.command == "stop":
        call("POST", f"/api/runs/{args.run_id}/stop")
        print("stop requested")
    elif args.command == "stop-all":
        print(json.dumps(call("POST", "/api/runs/stop-all")))
    elif args.command == "undo":
        call("POST", f"/api/runs/{args.run_id}/undo")
        print("project reset to the checkpoint")
    elif args.command == "events":
        for event in call("GET", f"/api/runs/{args.run_id}/events"):
            print(f"{event['created_at']}  {event['type']}  {json.dumps(event['payload'])[:200]}")
    elif args.command == "usage":
        summary = call("GET", "/api/usage/summary")
        print(json.dumps(summary["totals"]))
        print(json.dumps(summary["runs"]))
    elif args.command == "workflows":
        for workflow in call("GET", "/api/workflows"):
            print(f"{workflow['id']}  {workflow['name']}  ({workflow['node_count']} steps)")


if __name__ == "__main__":
    main()
