"""Agent tools, follow-up tasks and the lessons memory."""
from __future__ import annotations

from pathlib import Path

from app import db, memory
from app.tools import agent_tools


def test_agent_tools_stay_inside_the_project(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def login():\n    return True\n", "utf-8")

    text = agent_tools.run(str(tmp_path), {"tool": "read", "path": "src/app.py"})
    assert "def login" in text and "<file path=\"src/app.py\">" in text

    listing = agent_tools.run(str(tmp_path), {"tool": "list", "path": "src"})
    assert "src/app.py" in listing

    hits = agent_tools.run(str(tmp_path), {"tool": "search", "query": "login"})
    assert "src/app.py:1" in hits

    assert "outside the project" in agent_tools.run(str(tmp_path), {"tool": "read", "path": "../outside.txt"})
    assert "not found" in agent_tools.run(str(tmp_path), {"tool": "read", "path": "missing.py"})


def test_tool_request_and_followup_parsing() -> None:
    assert agent_tools.request({"files": [{"path": "a.py", "content": ""}]}) is None
    assert agent_tools.request({"tool": "read", "path": "a.py"}) == {"tool": "read", "path": "a.py"}
    assert agent_tools.request({"tool": "shell", "path": "a.py"}) is None

    items = agent_tools.followups({"followup": [
        {"title": "Add tests", "agent": "tester", "description": "Cover the new route"},
        {"agent": "coder-backend"},
        {"title": "Update docs", "agent": "docs"},
    ]})
    assert items == [
        {"title": "Add tests", "agent": "tester", "description": "Cover the new route"},
        {"title": "Update docs", "agent": "docs", "description": ""},
    ]


def test_lessons_are_saved_once_and_capped() -> None:
    db.init_db()
    project_id = db.new_id()
    assert memory.remember_lesson(project_id, "Task failed: no tests ran in the worktree") is True
    assert memory.remember_lesson(project_id, "Task failed: no tests ran in the worktree") is False
    assert memory.remember_lesson(project_id, "short") is False

    for number in range(memory.MAX_LESSONS + 5):
        memory.remember_lesson(project_id, f"Lesson number {number} about this project")
    rows = db.query("SELECT content FROM memories WHERE project_id = ? AND kind = 'lesson'", (project_id,))
    assert len(rows) <= memory.MAX_LESSONS
    assert any("Task failed: no tests ran" in row["content"] for row in rows)
