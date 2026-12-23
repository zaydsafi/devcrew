"""Built-in team templates (workflow graphs) and prompt library entries."""
from __future__ import annotations

from typing import Any


def _node(node_id: str, title: str, agent_id: str, depends_on: list[str], x: int, y: int, *, kind: str = "agent", description: str = "", repeat: int = 1) -> dict[str, Any]:
    return {
        "id": node_id, "title": title, "agent_id": agent_id, "type": kind,
        "description": description, "depends_on": depends_on, "repeat": repeat, "x": x, "y": y,
    }


BUILTIN_WORKFLOWS: list[dict[str, Any]] = [
    {
        "id": "tpl-web",
        "name": "Web app team",
        "description": "Requirements, design, frontend and backend in parallel, tests, review, then approval.",
        "graph": {"nodes": [
            _node("n1", "Requirements", "analyst", [], 40, 60, description="Write user stories and acceptance criteria."),
            _node("n2", "Design", "architect", ["n1"], 280, 60, description="Design components, data model and API contract."),
            _node("n3", "Frontend", "coder-frontend", ["n2"], 520, 20, description="Build the user interface."),
            _node("n4", "Backend", "coder-backend", ["n2"], 520, 150, description="Build the server and API."),
            _node("n5", "Tests", "tester", ["n3", "n4"], 760, 90, description="Write and run tests for the acceptance criteria."),
            _node("n6", "Review", "reviewer", ["n5"], 1000, 90, description="Review the code for quality and performance."),
            _node("n7", "Approve merge", "manager", ["n6"], 1240, 90, kind="approval"),
        ]},
    },
    {
        "id": "tpl-api",
        "name": "API service team",
        "description": "Design, backend and database in parallel, tests, review, security, then approval.",
        "graph": {"nodes": [
            _node("n1", "Design API", "architect", [], 40, 60, description="Design the API contract and data model."),
            _node("n2", "API code", "coder-backend", ["n1"], 280, 20, description="Implement the API endpoints."),
            _node("n3", "Database", "coder-database", ["n1"], 280, 150, description="Write the schema migration and queries."),
            _node("n4", "Tests", "tester", ["n2", "n3"], 520, 90, description="Write and run integration tests."),
            _node("n5", "Review", "reviewer", ["n4"], 760, 90),
            _node("n6", "Security", "security", ["n5"], 1000, 90),
            _node("n7", "Approve merge", "manager", ["n6"], 1240, 90, kind="approval"),
        ]},
    },
    {
        "id": "tpl-mobile",
        "name": "Mobile app team",
        "description": "Requirements, design, frontend, tests, review, approval.",
        "graph": {"nodes": [
            _node("n1", "Requirements", "analyst", [], 40, 60),
            _node("n2", "Design", "architect", ["n1"], 280, 60),
            _node("n3", "Screens", "coder-frontend", ["n2"], 520, 60),
            _node("n4", "Tests", "tester", ["n3"], 760, 60),
            _node("n5", "Review", "reviewer", ["n4"], 1000, 60),
            _node("n6", "Approve merge", "manager", ["n5"], 1240, 60, kind="approval"),
        ]},
    },
    {
        "id": "tpl-desktop",
        "name": "Desktop app team",
        "description": "Design, backend and frontend in parallel, packaging, tests, approval.",
        "graph": {"nodes": [
            _node("n1", "Design", "architect", [], 40, 60),
            _node("n2", "Backend", "coder-backend", ["n1"], 280, 20),
            _node("n3", "Frontend", "coder-frontend", ["n1"], 280, 150),
            _node("n4", "Packaging and CI", "devops", ["n2", "n3"], 520, 90),
            _node("n5", "Tests", "tester", ["n4"], 760, 90),
            _node("n6", "Approve merge", "manager", ["n5"], 1000, 90, kind="approval"),
        ]},
    },
    {
        "id": "tpl-bugfix",
        "name": "Bug fix team",
        "description": "Debug with up to two passes, add a regression test, review, approval.",
        "graph": {"nodes": [
            _node("n1", "Find root cause and fix", "debugger", [], 40, 60, description="Reproduce the failure, find the root cause, fix it.", repeat=1),
            _node("n2", "Regression test", "tester", ["n1"], 280, 60, description="Add a test that fails before the fix and passes after."),
            _node("n3", "Review", "reviewer", ["n2"], 520, 60),
            _node("n4", "Approve merge", "manager", ["n3"], 760, 60, kind="approval"),
        ]},
    },
]

BUILTIN_PROMPTS: list[dict[str, str]] = [
    {"id": "pr-feature", "title": "Plan a feature", "tags": "planning,feature", "body": "Break this feature into small tasks that can run in parallel. For each task, list the files it touches and how to test it."},
    {"id": "pr-review", "title": "Review a diff", "tags": "review,quality", "body": "Review the current diff. List findings by severity (blocking, major, minor) with file and line, and suggest a simpler fix when one exists."},
    {"id": "pr-tests", "title": "Write tests for a function", "tags": "tests", "body": "Write unit tests for the main function. Cover normal input, empty input, and one invalid input. Use the test framework already in the project."},
    {"id": "pr-security", "title": "Security check", "tags": "security", "body": "Check the changed code for injection, missing input checks, missing auth and hard-coded secrets. Give a concrete fix for each finding."},
    {"id": "pr-debug", "title": "Debug a failure", "tags": "debug", "body": "Here is the failing output. State the root cause in one sentence, then give the smallest fix and a regression test."},
]
