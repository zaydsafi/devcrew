"""Read-only tools that a coding agent can ask for in the middle of a task.

The model answers with JSON that has a "tool" key instead of files. The engine
runs the tool inside the task worktree and sends the text back as data. Every
path stays inside the project folder.
"""
from __future__ import annotations

from typing import Any

from . import index, paths

MAX_READ_CHARS = 12_000
MAX_LIST_FILES = 200
MAX_SEARCH_HITS = 30
TOOL_NAMES = {"read", "search", "list"}

INSTRUCTIONS = (
    "Before you write files you may inspect the project. Return only JSON with one of these shapes:\n"
    "- {\"tool\": \"read\", \"path\": \"src/app.py\"} to read one file\n"
    "- {\"tool\": \"search\", \"query\": \"login\"} to find a word in the code\n"
    "- {\"tool\": \"list\", \"path\": \"src\"} to list files (path is optional)\n"
    "To finish, return {\"summary\": ..., \"files\": [{\"path\": ..., \"content\": ...}], \"notes\": ...}.\n"
    "Use a relative path. Do not read the same file twice."
)


def request(data: Any) -> dict[str, str] | None:
    """Return the tool request from a model reply, or None when the reply writes files."""
    if not isinstance(data, dict) or data.get("files"):
        return None
    tool = str(data.get("tool") or "").strip().lower()
    if tool not in TOOL_NAMES:
        return None
    action = {"tool": tool}
    for key in ("path", "query"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            action[key] = value.strip()[:300]
    return action


def list_files(root: str, prefix: str = "") -> str:
    """List text files under root, or under one subfolder."""
    from pathlib import Path

    prefix = prefix.strip("/ ")
    lines: list[str] = []
    base_path = Path(root).resolve()
    for path in index.iter_files(base_path, limit=2000):
        rel = path.relative_to(base_path).as_posix()
        if prefix and not rel.startswith(prefix.rstrip("/") + "/") and rel != prefix:
            continue
        lines.append(rel)
        if len(lines) >= MAX_LIST_FILES:
            break
    return "\n".join(lines)


def run(root: str, action: dict[str, str]) -> str:
    """Run one read-only tool inside root and return text for the model."""
    tool = action.get("tool")
    try:
        if tool == "read":
            rel = action.get("path") or ""
            if not rel:
                return 'No path given. Use {"tool": "read", "path": "relative/file.py"}.'
            text = paths.read_text(root, rel, max_bytes=MAX_READ_CHARS)
            return f'<file path="{rel}">\n{text[:MAX_READ_CHARS]}\n</file>'
        if tool == "search":
            query = action.get("query") or ""
            if not query:
                return 'No query given. Use {"tool": "search", "query": "function_name"}.'
            hits = index.search_symbol(root, query, limit=MAX_SEARCH_HITS)
            if not hits:
                return f"No matches for {query}."
            return "\n".join(f"{hit['path']}:{hit['line']}: {hit['text']}" for hit in hits)
        if tool == "list":
            listing = list_files(root, action.get("path") or "")
            return listing or "No files in that folder."
    except paths.OutsideProjectError:
        return "That path is outside the project folder. Use a relative path inside the project."
    except FileNotFoundError:
        return f"File not found: {action.get('path')}. Use a path from the file list."
    except (OSError, ValueError) as exc:
        return f"Tool error: {exc}"
    return f"Unknown tool {tool}. Use read, search or list."


def followups(data: Any, limit: int = 3) -> list[dict[str, str]]:
    """Follow-up tasks that a coder asks for, for example a missing test or a migration."""
    if not isinstance(data, dict):
        return []
    items = data.get("followup")
    if not isinstance(items, list):
        return []
    result: list[dict[str, str]] = []
    for item in items[:limit]:
        if not isinstance(item, dict):
            continue
        title = " ".join(str(item.get("title") or "").split())[:200]
        agent = str(item.get("agent") or "").strip()
        description = " ".join(str(item.get("description") or "").split())[:2000]
        if not title or not agent:
            continue
        result.append({"title": title, "agent": agent, "description": description})
    return result
