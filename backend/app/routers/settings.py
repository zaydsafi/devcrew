from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

from .. import access, db
from ..config import DEFAULT_SETTINGS, docker_available
from ..providers import registry

router = APIRouter(prefix="/api", tags=["settings"])

ALLOWED_KEYS = set(DEFAULT_SETTINGS)
# Any signed-in user may change these. All other settings belong to the owner.
USER_KEYS = {"theme", "language"}


@router.get("/settings")
def get_settings() -> dict:
    settings = db.get_settings()
    settings["docker_available"] = docker_available()
    settings["providers"] = list(registry.PROVIDERS)
    return settings


@router.put("/settings")
def put_settings(request: Request, values: dict[str, Any] = Body(...)) -> dict:
    unknown = set(values) - ALLOWED_KEYS
    if unknown:
        raise HTTPException(400, f"Unknown settings: {', '.join(sorted(unknown))}")
    # These settings start commands and change limits, so only an admin may set them.
    owner_keys = set(values) - USER_KEYS
    if owner_keys and not access.is_admin(getattr(request.state, "user", None)):
        raise HTTPException(403, f"Only an admin can change these settings: {', '.join(sorted(owner_keys))}")
    clean: dict[str, Any] = {}
    for key, value in values.items():
        if key in {"max_parallel_agents"}:
            value = max(1, min(10, int(value)))
        elif key in {"max_task_retries"}:
            value = max(0, min(5, int(value)))
        elif key == "device_wait_seconds":
            value = max(0, min(60, int(value)))
        elif key in {"run_token_limit"}:
            value = max(1000, int(value))
        elif key in {"run_cost_limit_usd"}:
            value = max(0.0, float(value))
        elif key in {"run_time_limit_minutes"}:
            value = max(1, int(value))
        elif key in {"provider"}:
            if value not in registry.PROVIDERS:
                raise HTTPException(400, "Unknown provider")
        elif key in {"theme"}:
            value = value if value in ("dark", "light") else "dark"
        elif key in {"sandbox", "demo_mode", "auto_route", "privacy_mode", "allow_signup", "admin_model_for_all"}:
            value = bool(value)
        elif key == "require_command_approval":
            value = None if value is None else bool(value)
        elif key in {"route_cheap_model", "route_strong_model", "route_private_model", "test_command", "default_agent_model", "dev_command"}:
            value = str(value or "").strip()
        elif key == "network_allow_list":
            if isinstance(value, str):
                items = value.replace(",", "\n").splitlines()
            elif isinstance(value, list):
                items = [str(item) for item in value]
            else:
                raise HTTPException(400, "network_allow_list must be a list of hosts")
            hosts = []
            for item in items:
                host = item.strip().lower()
                host = host.replace("https://", "").replace("http://", "").split("/")[0]
                if host and host not in hosts:
                    hosts.append(host[:120])
            if len(hosts) > 200:
                raise HTTPException(400, "The allow list is too long")
            value = hosts
        elif key == "language":
            value = value if value in ("en", "es") else "en"
        elif key == "team_name":
            value = str(value or "").strip()[:80] or "My team"
        clean[key] = value
    return db.set_settings(clean)
