"""Paths, defaults and feature flags. All values can be overridden by environment variables."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


VERSION = "0.7.0"


def data_dir() -> Path:
    path = Path(os.environ.get("DEVCREW_HOME") or (Path.home() / ".devcrew"))
    path.mkdir(parents=True, exist_ok=True)
    return path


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
