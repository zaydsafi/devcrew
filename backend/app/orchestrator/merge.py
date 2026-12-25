"""Merge a branch, and let an agent resolve conflict markers when needed."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from ..tools import git, paths

Resolver = Callable[[list[str], str], Awaitable[dict[str, str] | None]]


def merge_reason(output: str) -> str:
    """The first useful line of a Git merge failure, for a clear message."""
    for line in (output or "").splitlines():
        text = line.strip()
        if not text or text.startswith(("hint:", "On branch", "You have unmerged")):
            continue
        return text[:200]
    return "Git merge failed"


def has_markers(text: str) -> bool:
    return any(line.startswith(("<<<<<<<", "=======", ">>>>>>>")) for line in text.splitlines())


async def merge_with_resolver(root: str, branch: str, message: str, resolve: Resolver, log: Callable[[str, str], Awaitable[None]] | None = None) -> dict[str, Any]:
    """Merge `branch` into the current branch.

    On conflict, ask `resolve(conflicts, marked_files_text)` for full file
    contents without conflict markers. Try at most two times, then abort.
    """
    async def emit(text: str, level: str = "info") -> None:
        if log:
            await log(text, level)

    result = await git.begin_merge(root, branch, message)
    if result["ok"]:
        return {"ok": True, "conflicts": [], "resolved": [], "output": result.get("output", "")}
    conflicts = list(result.get("conflicts") or [])
    output = str(result.get("output") or "")
    if not conflicts:
        await git.merge_abort(root)
        return {"ok": False, "conflicts": [], "resolved": [], "output": output, "reason": merge_reason(output)}
    for attempt in range(2):
        marked = await git.read_conflicted(root, conflicts)
        if not marked:
            break
        await emit(f"Merge conflict in {', '.join(conflicts)}. Asking the agent to resolve it (attempt {attempt + 1}).", "warn")
        try:
            files = await resolve(conflicts, marked)
        except Exception as exc:  # noqa: BLE001 - a bad resolution is a failed attempt
            await emit(f"Conflict resolution attempt {attempt + 1} failed: {str(exc)[:300]}", "warn")
            files = None
        if not files:
            continue
        bad = [rel for rel, content in files.items() if not isinstance(content, str) or has_markers(content)]
        if bad:
            await emit(f"Resolution still has conflict markers in: {', '.join(bad)}", "warn")
            continue
        try:
            for rel, content in files.items():
                paths.write_text(root, rel, content)
        except Exception as exc:  # noqa: BLE001 - protect the project folder
            await emit(f"Resolution rejected: {str(exc)[:300]}", "warn")
            continue
        finished = await git.finish_merge(root, message)
        if finished["ok"]:
            await emit(f"Resolved merge conflict in {', '.join(conflicts)}.")
            return {"ok": True, "conflicts": conflicts, "resolved": sorted(files), "output": finished.get("output", "")}
        conflicts = list(finished.get("conflicts") or conflicts)
    await git.merge_abort(root)
    return {"ok": False, "conflicts": conflicts, "resolved": [], "output": output, "reason": merge_reason(output)}
