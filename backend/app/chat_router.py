"""Route chat messages to the related agents.

A small, visible keyword router (no hidden magic):
- a question (for example "How does login work?") gets a normal chat answer;
- a task (for example "Add a health check endpoint with a test") is split across
  the related agents: backend, frontend, database, tester, debugger, docs,
  security, reviewer, devops, architect, analyst, manager and custom agents.
The manager joins when two or more agents get a part.
"""
from __future__ import annotations

import re
from typing import Any

ACTION_WORDS = (
    "add", "build", "create", "implement", "fix", "update", "change", "refactor", "remove",
    "delete", "rename", "write", "make", "test", "debug", "document", "deploy", "review",
    "check", "secure", "migrate", "improve", "optimize", "wire", "hook", "connect", "setup",
    "set up", "configure", "support", "upgrade", "split", "move", "replace", "install",
    "broken", "failing", "fails", "crash", "crashes", "error", "errors",
)

KEYWORDS: dict[str, list[str]] = {
    "coder-backend": [
        "api", "endpoint", "endpoints", "route", "routes", "server", "handler", "handlers",
        "backend", "back end", "fastapi", "flask", "django", "express", "webhook", "webhooks",
        "request", "response", "middleware", "controller", "http",
    ],
    "coder-frontend": [
        "ui", "page", "button", "component", "components", "css", "style", "styles", "layout",
        "react", "vue", "angular", "svelte", "frontend", "front end", "screen", "form", "modal",
        "sidebar", "tab", "tabs", "theme", "dark mode", "responsive", "html",
    ],
    "coder-database": [
        "database", "db", "schema", "sql", "migration", "migrations", "table", "tables", "query",
        "queries", "index", "postgres", "postgresql", "mysql", "sqlite", "mongo", "redis",
    ],
    "tester": ["test", "tests", "pytest", "unit test", "unit tests", "coverage", "assert", "spec"],
    "debugger": [
        "bug", "bugs", "error", "errors", "crash", "crashes", "fix", "failing", "fails", "broken",
        "debug", "exception", "traceback", "issue", "problem", "does not work", "not working",
    ],
    "docs": ["readme", "docs", "documentation", "changelog", "guide", "comment", "comments", "manual"],
    "reviewer": ["review", "refactor", "clean up", "cleanup", "readability", "performance", "complexity"],
    "security": [
        "security", "secure", "auth", "authentication", "authorization", "login", "sign in",
        "signup", "password", "permission", "permissions", "vulnerability", "secret", "secrets",
        "token", "encrypt", "encryption", "csrf", "xss", "injection",
    ],
    "devops": [
        "deploy", "deployment", "docker", "dockerfile", "ci", "cd", "pipeline", "hosting",
        "nginx", "container", "release", "build script", "github actions", "workflow",
    ],
    "architect": ["architecture", "design", "structure", "restructure", "tech stack", "diagram"],
    "analyst": ["requirement", "requirements", "user story", "user stories", "acceptance criteria"],
}

TITLES: dict[str, str] = {
    "manager": "Plan and assign the work",
    "architect": "Design the solution",
    "analyst": "Write requirements",
    "coder-backend": "Build the backend part",
    "coder-frontend": "Build the interface part",
    "coder-database": "Design the data changes",
    "tester": "Add and run tests",
    "debugger": "Find and fix the cause",
    "reviewer": "Review the change",
    "critic": "Second review",
    "security": "Check security",
    "docs": "Update the docs",
    "devops": "Set up build and deploy",
}

MAX_AGENTS = 4
POLITE = re.compile(r"^(please|can you|could you|would you|will you|help me|i want you to|i need you to|let's|lets)\s+", re.I)
QUESTION_START = re.compile(r"^(how|what|why|where|when|who|which|is|are|does|do|did|should|would|could|can)\b(?!\s+you\b)", re.I)


def _has_phrase(text: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text) is not None


def _is_question(message: str) -> bool:
    text = message.strip()
    if QUESTION_START.match(text):
        return True
    return text.endswith("?") and not any(_has_phrase(text.lower(), word) for word in ACTION_WORDS)


def _is_task(message: str) -> bool:
    text = POLITE.sub("", message.strip()).lower()
    if _is_question(message):
        return False
    return any(_has_phrase(text, word) for word in ACTION_WORDS)


def _score(text: str, words: list[str]) -> int:
    return sum(1 for word in words if _has_phrase(text, word))


def route(message: str, roster: list[dict[str, Any]]) -> dict[str, Any]:
    """Return {"kind": "task" | "question", "assignments": [{"agent_id", "name", "title"}]}."""
    text = POLITE.sub("", message.strip()).lower()
    by_id = {agent["id"]: agent for agent in roster}
    if not _is_task(message):
        return {"kind": "question", "assignments": []}

    scored: list[tuple[int, str]] = []
    for agent_id, words in KEYWORDS.items():
        if agent_id not in by_id:
            continue
        score = _score(text, words)
        if score:
            scored.append((score, agent_id))

    # Custom agents (and renamed agents) join when their name or role words appear in the message.
    for agent in roster:
        agent_id = agent["id"]
        if agent_id in KEYWORDS:
            continue
        tokens = [
            token for token in re.findall(r"[a-z0-9]+", f"{agent.get('name', '')} {agent.get('role', '')}".lower())
            if len(token) > 3 and token not in {"agent", "coder", "code", "build", "write", "work", "helper"}
        ]
        score = sum(1 for token in tokens if _has_phrase(text, token))
        if score:
            scored.append((score, agent_id))

    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = [agent_id for _score_value, agent_id in scored[:MAX_AGENTS]] if scored else []
    if not chosen:
        chosen = ["manager"] if "manager" in by_id else []
    elif len(chosen) > 1 and "manager" in by_id and "manager" not in chosen:
        chosen = ["manager", *chosen[: MAX_AGENTS - 1]]

    assignments = [
        {"agent_id": agent_id, "name": by_id[agent_id]["name"], "title": TITLES.get(agent_id, "Help with this task")}
        for agent_id in chosen
    ]
    return {"kind": "task", "assignments": assignments}
