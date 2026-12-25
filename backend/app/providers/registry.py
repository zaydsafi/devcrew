"""Provider table. No model names or keys are hard-coded in the engine."""
from __future__ import annotations

from typing import Any

PROVIDERS: dict[str, dict[str, Any]] = {
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "prefix": "openrouter/",
        "key_url": "https://openrouter.ai/keys",
        "models_endpoint": "/models",
        "default_model": "openrouter/auto",
        "supports_models": True,
        # The model list is public, so a separate call proves that the key works.
        "check_endpoint": "/key",
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "prefix": "",
        "key_url": "https://platform.openai.com/api-keys",
        "models_endpoint": "/models",
        "default_model": "gpt-4o-mini",
        "supports_models": True,
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "base_url": "https://api.anthropic.com",
        "prefix": "anthropic/",
        "key_url": "https://console.anthropic.com/settings/keys",
        "models_endpoint": "",
        "default_model": "anthropic/claude-3-5-sonnet-latest",
        "supports_models": False,
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com",
        "prefix": "gemini/",
        "key_url": "https://aistudio.google.com/apikey",
        "models_endpoint": "",
        "default_model": "gemini/gemini-2.0-flash",
        "supports_models": False,
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "prefix": "groq/",
        "key_url": "https://console.groq.com/keys",
        "models_endpoint": "/models",
        "default_model": "groq/llama-3.3-70b-versatile",
        "supports_models": True,
    },
    "mistral": {
        "label": "Mistral",
        "base_url": "https://api.mistral.ai/v1",
        "prefix": "mistral/",
        "key_url": "https://console.mistral.ai/api-keys",
        "models_endpoint": "/models",
        "default_model": "mistral/mistral-small-latest",
        "supports_models": True,
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "prefix": "deepseek/",
        "key_url": "https://platform.deepseek.com/api_keys",
        "models_endpoint": "/models",
        "default_model": "deepseek/deepseek-chat",
        "supports_models": True,
    },
    "ollama": {
        "label": "Ollama (local, free)",
        "base_url": "http://127.0.0.1:11434",
        "prefix": "ollama/",
        "key_url": "https://ollama.com/download",
        "models_endpoint": "/api/tags",
        "default_model": "ollama/llama3.1",
        "supports_models": True,
        "needs_key": False,
    },
    "custom": {
        "label": "OpenAI-compatible URL",
        "base_url": "",
        "prefix": "openai/",
        "key_url": "",
        "models_endpoint": "/models",
        "default_model": "",
        "supports_models": True,
    },
}

FREE_MARKERS = (":free", "-free", "free-")


def get(name: str) -> dict[str, Any]:
    if name not in PROVIDERS:
        raise KeyError(f"Unknown provider: {name}")
    return PROVIDERS[name]


def qualify_model(provider: str, model: str) -> str:
    """Turn a bare model id into the string LiteLLM expects."""
    if not model:
        return get(provider)["default_model"]
    if "/" in model and model.split("/", 1)[0] in {
        "openrouter", "openai", "anthropic", "gemini", "groq", "mistral", "deepseek", "ollama",
    }:
        return model
    if provider == "custom":
        return f"custom/{model}"
    return f"{get(provider)['prefix']}{model}"


def is_free(model: str) -> bool:
    lowered = model.lower()
    return any(marker in lowered for marker in FREE_MARKERS) or lowered.startswith("ollama/")
