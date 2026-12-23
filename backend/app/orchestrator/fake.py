"""Fake model for tests and demo mode. Deterministic, offline, clearly marked as demo output."""
from __future__ import annotations

import json
import re


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:40] or "task"


def _resolve_conflict_block(text: str) -> str:
    """Pick the 'ours' lines from Git conflict markers."""
    out: list[str] = []
    state = "normal"
    for line in text.splitlines():
        if line.startswith("<<<<<<<"):
            state = "ours"
            continue
        if line.startswith("======="):
            state = "theirs"
            continue
        if line.startswith(">>>>>>>"):
            state = "normal"
            continue
        if state in ("normal", "ours"):
            out.append(line)
    return "\n".join(out) + "\n"


def _resolve_demo_conflicts(prompt: str) -> list[dict]:
    files: list[dict] = []
    for match in re.finditer(r'<file path="([^"]+)">\n(.*?)\n</file>', prompt, re.DOTALL):
        path, body = match.group(1), match.group(2)
        resolved = _resolve_conflict_block(body)
        files.append({"path": path, "content": resolved})
    return files


def output(kind: str, prompt: str, title: str = "") -> str:
    if kind == "plan":
        return json.dumps({
            "tasks": [
                {
                    "title": "Demo backend task",
                    "agent": "coder-backend",
                    "description": "Write a demo backend note for the fake model.",
                    "files": ["devcrew_demo/backend.md"],
                    "depends_on": [],
                },
                {
                    "title": "Demo frontend task",
                    "agent": "coder-frontend",
                    "description": "Write a demo frontend note for the fake model.",
                    "files": ["devcrew_demo/frontend.md"],
                    "depends_on": [],
                },
            ]
        })
    if kind == "requirements":
        return (
            "# Requirements (demo)\n\nThis output comes from the offline fake model.\n\n"
            "- US1: As a user, I want the requested change.\n"
            "- AC1: The test suite passes after the change.\n"
            "- AC2: The change is limited to the project folder.\n"
        )
    if kind == "design":
        return (
            "# Design (demo)\n\n- Components: backend and frontend notes.\n"
            "- Data: none for the demo.\n- API: none for the demo.\n"
            "- Decision: keep the demo files separate so they are easy to delete.\n"
        )
    if kind == "code":
        slug = _slug(title or "demo")
        return json.dumps({
            "summary": f"Demo output for '{title or 'task'}'.",
            "files": [{
                "path": f"devcrew_demo/{slug}.md",
                "content": f"# Demo output\n\nTask: {title or 'task'}\n\nThis file was written by the offline fake model.\n",
            }],
            "notes": "Demo mode: connect a real model for real code.",
        })
    if kind == "tests":
        content = (
            "def test_demo_placeholder():\n"
            "    \"\"\"Demo test written by the offline fake model.\"\"\"\n"
            "    assert 1 + 1 == 2\n"
        )
        return json.dumps({
            "summary": "Add a demo test.",
            "files": [{"path": "tests/test_devcrew_demo.py", "content": content}],
            "notes": "",
        })
    if kind == "debug":
        return json.dumps({
            "root_cause": "Demo mode: no real root cause analysis.",
            "summary": "Demo debugger produced no code change.",
            "files": [],
            "notes": "",
        })
    if kind == "review":
        return "No blocking findings.\n\nMINOR: Demo output from the offline fake model.\n"
    if kind == "self_review":
        return "No blocking findings.\n\nSelf-review (demo): the first review matches the diff.\n"
    if kind == "merge":
        return json.dumps({"summary": "Demo merge resolution: kept the first side of each conflict.", "files": _resolve_demo_conflicts(prompt), "notes": "Demo mode."})
    if kind == "security":
        return "No high-risk issues.\n\nLOW: Demo output from the offline fake model.\n"
    if kind == "docs":
        return json.dumps({
            "summary": "Demo documentation.",
            "files": [{
                "path": "DEVCREW_DEMO_README.md",
                "content": "# Demo run\n\nThis run used the offline fake model. No real code was generated.\n",
            }],
        })
    return "Demo output from the offline fake model."
