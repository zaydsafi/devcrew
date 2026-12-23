"""Shell access. Runs in the project folder with a timeout. Approval is enforced by the engine."""
from __future__ import annotations

import asyncio
import os
import shutil
import sys


class CommandResult(dict):
    @property
    def ok(self) -> bool:
        return self.get("code") == 0


async def run(args: list[str], cwd: str, timeout: int = 300, env: dict[str, str] | None = None) -> dict:
    merged_env = os.environ.copy()
    merged_env.update({"GIT_TERMINAL_PROMPT": "0", "CI": "1"})
    if env:
        merged_env.update(env)
    try:
        process = await asyncio.create_subprocess_exec(
            *args, cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=merged_env,
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout)
        return {"code": process.returncode or 0, "output": stdout.decode("utf-8", errors="replace")[-60_000:]}
    except asyncio.TimeoutError:
        try:
            process.kill()
        except Exception:
            pass
        return {"code": 124, "output": f"Command timed out after {timeout}s: {' '.join(args)}"}
    except FileNotFoundError as exc:
        return {"code": 127, "output": str(exc)}


def shell_argv(command: str) -> list[str]:
    if sys.platform.startswith("win"):
        return ["cmd", "/c", command]
    return ["/bin/sh", "-lc", command]


async def run_command(command: str, cwd: str, timeout: int = 300) -> dict:
    return await run(shell_argv(command), cwd, timeout)


def _pytest_command() -> str:
    import importlib.util

    if importlib.util.find_spec("pytest") is not None:
        return f'"{sys.executable}" -m pytest -q'
    pytest_bin = shutil.which("pytest")
    if pytest_bin:
        return f'"{pytest_bin}" -q'
    return "python -m pytest -q"


def _is_test_file(path: object, root: object) -> bool:
    from pathlib import Path

    from ..config import SKIP_DIRS

    file = Path(path)
    if any(part in SKIP_DIRS or part == ".venv" for part in file.relative_to(root).parts):
        return False
    return file.name.startswith("test_") or file.name.endswith("_test.py")


def no_tests_collected(result: dict) -> bool:
    """True when the test runner started but found no tests (pytest exit code 5).

    A project with no tests must not fail a run. The caller can log it and go on.
    """
    if result.get("code") != 5:
        return False
    output = str(result.get("output") or "").lower()
    return "no tests ran" in output or "collected 0 items" in output


def detect_test_command(project_path: str) -> str | None:
    from pathlib import Path

    root = Path(project_path)
    has_python_tests = False
    tests_dir = root / "tests"
    if tests_dir.is_dir():
        has_python_tests = any(_is_test_file(path, root) for path in tests_dir.rglob("*.py"))
    if not has_python_tests:
        for path in root.rglob("*.py"):
            if not _is_test_file(path, root):
                continue
            has_python_tests = True
            break
    package_json = root / "package.json"
    if has_python_tests:
        return _pytest_command()
    if package_json.exists():
        try:
            import json

            scripts = json.loads(package_json.read_text("utf-8")).get("scripts", {})
            if "test" in scripts:
                return "npm test -- --run"
        except Exception:
            pass
    return None
