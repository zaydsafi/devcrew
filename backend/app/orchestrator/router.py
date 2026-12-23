"""Automatic model routing.

A small, visible heuristic (no hidden magic):
- privacy mode sends every step to the private model (for example a local Ollama model);
- complex steps (requirements, design, plan, debug, review, security, merge) use the strong model;
- simple steps (docs, tests, short code or text) use the cheap model;
- other steps stay on the agent's own model.
Each setting is optional. Empty means "use the agent or default model".
"""
from __future__ import annotations

from typing import Any

STRONG_KINDS = {"requirements", "design", "plan", "debug", "review", "self_review", "security", "merge"}
CHEAP_KINDS = {"docs", "tests"}
HARD_WORDS = ("refactor", "architecture", "concurrency", "security", "migration", "race", "deadlock", "encrypt")


def is_hard_prompt(kind: str, prompt: str) -> bool:
    if kind in STRONG_KINDS:
        return True
    if kind in CHEAP_KINDS:
        return False
    lower = prompt.lower()
    return len(prompt) > 5000 or any(word in lower for word in HARD_WORDS)


def pick(settings: dict[str, Any], kind: str, prompt: str, primary: str, fallback: str = "") -> tuple[str, str, str]:
    """Return (model, fallback, reason)."""
    if not settings.get("auto_route"):
        return primary, fallback, "agent model"
    private = str(settings.get("route_private_model") or "").strip()
    if settings.get("privacy_mode") and private:
        return private, "", "privacy mode: private model"
    strong = str(settings.get("route_strong_model") or "").strip()
    cheap = str(settings.get("route_cheap_model") or "").strip()
    hard = is_hard_prompt(kind, prompt)
    if hard and strong:
        choice, reason = strong, f"strong model for {kind}"
    elif not hard and cheap:
        choice, reason = cheap, f"cheap model for {kind}"
    else:
        return primary, fallback, "agent model (no route model set for this step)"
    alt = primary if choice != primary else fallback
    return choice, alt, reason
