"""Local plugin files in <data>/plugins/<name>.py.

A plugin is a Python file that defines:

    NAME = "my-plugin"
    DESCRIPTION = "What it does"
    TOOLS = [{"name": "hello", "description": "Say hello"}]
    def call(tool: str, args: dict) -> str: ...

Plugins run in the same Python process as DevCrew. Only install code you trust.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

from ..config import data_dir

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")


class PluginError(ValueError):
    pass


def plugins_dir() -> Path:
    path = data_dir() / "plugins"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _file(name: str) -> Path:
    if not NAME_RE.match(name):
        raise PluginError("Plugin name must use lower-case letters, numbers, '-' or '_' (2 to 40 chars)")
    return plugins_dir() / f"{name}.py"


def _load(name: str) -> Any:
    path = _file(name)
    if not path.is_file():
        raise PluginError(f"Plugin not found: {name}")
    spec = importlib.util.spec_from_file_location(f"devcrew_plugin_{name.replace('-', '_')}", path)
    if spec is None or spec.loader is None:
        raise PluginError(f"Cannot load plugin: {name}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - show the plugin error to the user
        raise PluginError(f"Plugin '{name}' failed to load: {exc}") from None
    if not callable(getattr(module, "call", None)):
        raise PluginError(f"Plugin '{name}' needs a call(tool, args) function")
    return module


def describe(path: Path) -> dict[str, Any]:
    name = path.stem
    try:
        module = _load(name)
        tools = []
        for tool in getattr(module, "TOOLS", []) or []:
            if isinstance(tool, dict) and tool.get("name"):
                tools.append({"name": str(tool["name"])[:80], "description": str(tool.get("description") or "")[:400]})
        return {
            "name": name, "description": str(getattr(module, "DESCRIPTION", "") or "")[:400],
            "tools": tools, "ok": True, "error": "",
        }
    except PluginError as exc:
        return {"name": name, "description": "", "tools": [], "ok": False, "error": str(exc)}


def list_plugins() -> list[dict]:
    return [describe(path) for path in sorted(plugins_dir().glob("*.py"))]


def save_plugin(name: str, code: str) -> dict:
    path = _file(name)
    if "def call(" not in code:
        raise PluginError("A plugin file needs a `def call(tool, args)` function")
    path.write_text(code, "utf-8")
    info = describe(path)
    if not info.get("ok"):
        path.unlink(missing_ok=True)
        raise PluginError(info.get("error") or "Plugin failed to load")
    return info


def delete_plugin(name: str) -> bool:
    path = _file(name)
    if not path.is_file():
        return False
    path.unlink()
    return True


def call_plugin(name: str, tool: str, args: dict[str, Any] | None = None) -> str:
    module = _load(name)
    tools = [str(t.get("name")) for t in (getattr(module, "TOOLS", []) or []) if isinstance(t, dict)]
    if tools and tool not in tools:
        raise PluginError(f"Plugin '{name}' does not offer tool '{tool}'. It offers: {', '.join(tools)}")
    try:
        result = module.call(tool, args or {})
    except Exception as exc:  # noqa: BLE001 - show plugin failures to the caller
        raise PluginError(f"Plugin '{name}' failed: {exc}") from None
    return str(result)[:30_000]
