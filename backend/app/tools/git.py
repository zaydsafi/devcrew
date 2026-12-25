"""Git helpers: repo bootstrap, checkpoints, run branches, worktrees, merge and undo."""
from __future__ import annotations

from pathlib import Path

from . import shell

GIT_IDENTITY = ["-c", "user.name=DevCrew", "-c", "user.email=devcrew@localhost"]


class GitError(RuntimeError):
    pass


async def git(cwd: str, *args: str, timeout: int = 120) -> dict:
    return await shell.run(["git", *GIT_IDENTITY, *args], cwd, timeout=timeout)


async def _must(cwd: str, *args: str) -> str:
    result = await git(cwd, *args)
    if result["code"] != 0:
        raise GitError(f"git {' '.join(args)} failed: {result['output'][-2000:]}")
    return result["output"]


async def ensure_repo(path: str) -> str:
    """Make sure the folder is a Git repo with at least one commit. Returns the default branch name."""
    root = Path(path)
    if not (root / ".git").exists():
        await _must(path, "init", "-q")
        await _must(path, "checkout", "-q", "-b", "main")
        ignore = root / ".gitignore"
        if not ignore.exists():
            ignore.write_text(".devcrew/\nnode_modules/\n.venv/\n__pycache__/\n.pytest_cache/\n.env\n", "utf-8")
        await _must(path, "add", "-A")
        await _must(path, "commit", "-q", "-m", "DevCrew: initial commit", "--allow-empty")
    branch = (await _must(path, "rev-parse", "--abbrev-ref", "HEAD")).strip()
    if branch == "HEAD":  # detached
        await _must(path, "checkout", "-q", "main")
        branch = "main"
    return branch


async def current_branch(path: str) -> str:
    return (await _must(path, "rev-parse", "--abbrev-ref", "HEAD")).strip()


async def base_branch(path: str) -> str:
    """The branch a new run starts from.

    A failed or interrupted run can leave the project on its own
    `devcrew/run-...` branch. A new run must not start from that branch, or
    every run would stack on the run before it. In that case go back to the
    project branch (`main`, then `master`, then the first other branch).
    """
    branch = await ensure_repo(path)
    if not branch.startswith("devcrew/"):
        return branch
    available = [line.strip().lstrip("* ").strip() for line in (await _must(path, "branch", "--list", "--format=%(refname:short)")).splitlines() if line.strip()]
    choices = [name for name in ("main", "master") if name in available]
    choices += [name for name in available if name not in ("main", "master") and not name.startswith("devcrew/")]
    for name in choices:
        checkout = await git(path, "checkout", "-q", name)
        if checkout["code"] == 0:
            return name
    return branch


async def head_commit(path: str) -> str:
    return (await _must(path, "rev-parse", "HEAD")).strip()


async def checkpoint(path: str, message: str) -> str:
    """Commit pending changes so the run can be undone."""
    status = await _must(path, "status", "--porcelain")
    if status.strip():
        await _must(path, "add", "-A")
        await _must(path, "commit", "-q", "-m", message)
    return await head_commit(path)


async def start_run_branch(path: str, run_id: str, base_branch: str) -> tuple[str, str]:
    base_commit = await checkpoint(path, "DevCrew: checkpoint before run")
    branch = f"devcrew/run-{run_id[:8]}"
    existing = await git(path, "rev-parse", "--verify", "--quiet", branch)
    if existing["code"] != 0:
        await _must(path, "checkout", "-q", "-b", branch, base_commit)
    else:
        await _must(path, "checkout", "-q", branch)
    return branch, base_commit


async def add_worktree(repo: str, worktree_path: str, branch: str, base: str = "HEAD") -> None:
    Path(worktree_path).parent.mkdir(parents=True, exist_ok=True)
    await _must(repo, "worktree", "add", "-q", "-B", branch, worktree_path, base)


async def remove_worktree(repo: str, worktree_path: str) -> None:
    await git(repo, "worktree", "remove", "--force", worktree_path)


async def commit_all(worktree: str, message: str) -> bool:
    status = await _must(worktree, "status", "--porcelain")
    if not status.strip():
        return False
    await _must(worktree, "add", "-A")
    await _must(worktree, "commit", "-q", "-m", message)
    return True


async def merge_branch(repo: str, branch: str, message: str) -> dict:
    result = await git(repo, "merge", "--no-ff", "-m", message, branch)
    if result["code"] != 0:
        conflicts = (await git(repo, "diff", "--name-only", "--diff-filter=U"))["output"].strip()
        await git(repo, "merge", "--abort")
        return {"ok": False, "conflicts": [line for line in conflicts.splitlines() if line.strip()], "output": result["output"]}
    return {"ok": True, "conflicts": [], "output": result["output"]}


def _conflict_list(output: str) -> list[str]:
    return [line.strip() for line in output.splitlines() if line.strip()]


def _nothing_to_commit(output: str) -> bool:
    """True when Git has no new commit to make (nothing changed)."""
    text = (output or "").lower()
    return "nothing to commit" in text or "no changes added to commit" in text


async def begin_merge(repo: str, branch: str, message: str) -> dict:
    """Start a merge and leave conflicts in the working tree for an agent to resolve."""
    result = await git(repo, "merge", "--no-ff", "--no-commit", "-m", message, branch)
    if result["code"] == 0:
        # A clean merge with --no-commit still needs the commit.
        committed = await git(repo, "commit", "-q", "-m", message)
        if committed["code"] != 0:
            # A branch with no new content is not a merge problem.
            if _nothing_to_commit(committed["output"] + result["output"]):
                return {"ok": True, "conflicts": [], "output": result["output"], "empty": True}
            await git(repo, "merge", "--abort")
            return {"ok": False, "conflicts": [], "output": committed["output"]}
        return {"ok": True, "conflicts": [], "output": result["output"]}
    conflicts = (await git(repo, "diff", "--name-only", "--diff-filter=U"))["output"]
    return {"ok": False, "conflicts": _conflict_list(conflicts), "output": result["output"]}


async def read_conflicted(repo: str, files: list[str], max_chars: int = 60_000) -> str:
    """Return conflicted files with markers as data, inside <file> tags."""
    chunks: list[str] = []
    used = 0
    for rel in files:
        try:
            target = (Path(repo).resolve() / rel).resolve()
            if Path(repo).resolve() not in target.parents:
                continue
            text = target.read_text("utf-8", errors="replace")
        except OSError:
            continue
        snippet = text[: max(0, max_chars - used)]
        chunks.append(f'<file path="{rel}">\n{snippet}\n</file>')
        used += len(snippet)
        if used >= max_chars:
            break
    return "\n".join(chunks)


async def finish_merge(repo: str, message: str) -> dict:
    """Stage the working tree and commit the merge, or abort when files are still unmerged."""
    await git(repo, "add", "-A")
    unmerged = (await git(repo, "diff", "--name-only", "--diff-filter=U"))["output"]
    conflicts = _conflict_list(unmerged)
    if conflicts:
        return {"ok": False, "conflicts": conflicts, "output": "Some files are still unmerged"}
    committed = await git(repo, "commit", "-q", "-m", message)
    if committed["code"] != 0:
        if _nothing_to_commit(committed["output"]):
            return {"ok": True, "conflicts": [], "output": committed["output"], "empty": True}
        return {"ok": False, "conflicts": conflicts, "output": committed["output"]}
    return {"ok": True, "conflicts": [], "output": committed["output"]}


async def merge_abort(repo: str) -> None:
    await git(repo, "merge", "--abort")


async def diff(repo: str, base: str, head: str) -> str:
    result = await git(repo, "diff", f"{base}..{head}")
    return result["output"][:120_000]


async def undo(path: str, base_branch: str, base_commit: str, run_branch: str | None) -> None:
    await git(path, "merge", "--abort")
    await _must(path, "checkout", "-q", base_branch)
    await _must(path, "reset", "--hard", base_commit)
    if run_branch:
        await git(path, "branch", "-D", run_branch)
