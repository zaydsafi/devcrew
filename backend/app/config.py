"""Paths, defaults and feature flags. All values can be overridden by environment variables."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


VERSION = "0.8.0"


def _legacy_home() -> Path:
    return Path.home() / ".devcrew"


def default_home() -> tuple[Path, str]:
    """The one data folder for this user, and where the choice came from.

    The browser app and the desktop app run the same server, so they read the
    same folder and share accounts, settings, keys and projects. A folder that
    already holds a database keeps being used, so an older install never loses
    its data.
    """
    override = os.environ.get("DEVCREW_HOME")
    if override:
        return Path(override), "DEVCREW_HOME"
    legacy = _legacy_home()
    if (legacy / "devcrew.sqlite3").is_file():
        return legacy, "existing ~/.devcrew"
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "DevCrew", "Windows app data"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "DevCrew", "macOS app data"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "devcrew", "XDG data home"


def data_dir() -> Path:
    path, _ = default_home()
    path.mkdir(parents=True, exist_ok=True)
    return path


def home_source() -> str:
    return default_home()[1]


def db_path() -> Path:
    return data_dir() / "devcrew.sqlite3"


def worktree_dir() -> Path:
    path = data_dir() / "worktrees"
    path.mkdir(parents=True, exist_ok=True)
    return path


def docker_available() -> bool:
    return shutil.which("docker") is not None and os.environ.get("DEVCREW_NO_DOCKER") != "1"


def host() -> str:
    return os.environ.get("DEVCREW_HOST", "127.0.0.1")



def port() -> int:
    return int(os.environ.get("DEVCREW_PORT", "8000"))


DEFAULT_SETTINGS: dict[str, object] = {
    "provider": "openrouter",
    "theme": "dark",
    "max_parallel_agents": 3,
    "run_token_limit": 200_000,
    "run_cost_limit_usd": 2.0,
    "run_time_limit_minutes": 45,
    "require_command_approval": None,  # None = automatic: required when Docker is absent
    "sandbox": True,
    "default_agent_model": "",
    "admin_model_for_all": False,
    "demo_mode": False,
    "test_command": "",  # empty = detect
    "dev_command": "",  # live server command; {port} is replaced; empty = detect
    "max_task_retries": 1,  # a failed coder task is retried this many times
    "device_wait_seconds": 10,  # a run waits this long for an allowed device to answer
    # Automatic model routing (heuristic by step kind, prompt size and privacy)
    "auto_route": False,
    "route_cheap_model": "",
    "route_strong_model": "",
    "route_private_model": "",
    "privacy_mode": False,
    # Network allow list for web tools. Empty list = allow all hosts.
    "network_allow_list": [],
    "language": "en",
    "team_name": "My team",
    # SaaS: anyone can make an account. An admin can close sign-ups at any time.
    "allow_signup": True,
}

SKIP_DIRS = {
    ".git",
    ".devcrew",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".next",
    "target",
}

TEXT_SUFFIXES = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".txt", ".yml", ".yaml",
    ".toml", ".cfg", ".ini", ".html", ".css", ".sql", ".sh", ".rs", ".go", ".java",
    ".c", ".h", ".cpp", ".rb", ".php", ".env.example", ".gitignore", ".dockerfile",
}

MAX_FILE_BYTES = 400_000
