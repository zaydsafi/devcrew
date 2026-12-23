"""Project memory: keep short lessons from runs so later runs do not repeat a mistake."""
from __future__ import annotations

from . import db

MAX_LESSONS = 30
MAX_CHARS = 500


def remember_lesson(project_id: str, content: str) -> bool:
    """Save one lesson for a project. Returns False when it is empty or already saved."""
    text = " ".join(str(content or "").split())[:MAX_CHARS]
    if len(text) < 12:
        return False
    saved = db.query(
        "SELECT id, content FROM memories WHERE project_id = ? AND kind = 'lesson' ORDER BY created_at DESC",
        (project_id,),
    )
    if any(row["content"] == text for row in saved):
        return False
    for row in saved[MAX_LESSONS - 1:]:
        db.execute("DELETE FROM memories WHERE id = ?", (row["id"],))
    db.insert("memories", {
        "id": db.new_id(), "project_id": project_id, "kind": "lesson",
        "content": text, "created_at": db.now(),
    })
    return True
