"""LiteLLM adapter: retries with backoff, streaming, token and cost reporting, fallback model."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from .. import secrets, userdata
from . import registry

StreamCallback = Callable[[str], Awaitable[None]] | None


class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class Completion:
    text: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost: float = 0.0
    fake: bool = False

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def litellm_available() -> bool:
    try:
        import litellm  # noqa: F401

        return True
    except Exception:
        return False


def resolve_model(provider: str, model: str) -> str:
    return registry.qualify_model(provider, model)


def _is_retryable(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    return any(word in name for word in ("ratelimit", "timeout", "connection", "serviceunavailable", "internalserver", "apiconnection"))


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "0.0.0.0", "host.docker.internal"}


def is_local_url(url: str) -> bool:
    """True for a model server on this machine, so no internet is needed."""
    try:
        host = (url or "").split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].strip().lower()
    except Exception:
        return False
    return host in LOCAL_HOSTS or host.endswith(".local") or host.endswith(".localhost")


def _status_of(exc: Exception) -> int:
    """The HTTP status of a provider error, from an attribute or from its text."""
    for attr in ("status_code", "http_status", "code"):
        try:
            code = int(getattr(exc, attr, 0) or 0)
        except (TypeError, ValueError):
            continue
        if 100 <= code <= 599:
            return code
    match = re.search(r"\b([45]\d\d)\b", str(exc)[:500])
    return int(match.group(1)) if match else 0


def _short_detail(exc: Exception, limit: int = 180) -> str:
    text = " ".join(str(exc).split())
    return text[:limit] + ("..." if len(text) > limit else "")


def friendly_error(exc: Exception, model: str = "") -> tuple[str, bool]:
    """A short, clear message for a provider failure, and whether a retry can help."""
    code = _status_of(exc)
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if code in (401, 403) or "authentication" in name or "permission" in name:
        return (
            f"The provider refused the API key ({code or 'auth error'}). "
            "Save a valid key under Settings -> Model keys and press Test.",
            False,
        )
    if code == 404 or "notfound" in name or "not found" in text:
        return (
            "The provider does not know this model or function (404). "
            f"Check the model name ({model or 'not set'}) and load the model list again in Settings. "
            "A key from another provider also gives this error.",
            False,
        )
    if code == 400 and "model" in text and any(
        word in text for word in ("not a valid", "invalid", "unknown", "does not exist", "not found")
    ):
        return (
            "The provider does not accept this model name "
            f"({model or 'not set'}). Press Load models in Settings, then pick a model from the list.",
            False,
        )
    if code == 402 or "insufficient" in text or "quota" in text or "credit" in text:
        return (
            "The provider account has no credit or reached its quota. "
            "Add credit, or choose another model or provider.",
            False,
        )
    if code == 429 or "ratelimit" in name:
        return "The provider is rate-limiting this key (429). Wait a moment and try again.", True
    if code >= 500 or _is_retryable(exc):
        return f"The provider had a temporary problem ({code or 'network'}). Try again.", True
    return f"Provider error: {_short_detail(exc)}", _is_retryable(exc)


async def _call_once(
    model: str,
    messages: list[dict[str, str]],
    *,
    provider: str,
    api_key: str | None,
    api_base: str | None,
    temperature: float,
    max_tokens: int | None,
    json_mode: bool,
    stream_cb: StreamCallback,
) -> Completion:
    try:
        import litellm
    except Exception as exc:  # pragma: no cover - depends on install
        raise ProviderError("LiteLLM is not installed. Run scripts/install.sh.", retryable=False) from exc

    litellm.suppress_debug_info = True
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    if api_key:
        kwargs["api_key"] = api_key
    if api_base:
        kwargs["api_base"] = api_base
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        if stream_cb is not None:
            kwargs["stream"] = True
            kwargs["stream_options"] = {"include_usage": True}
            response = await litellm.acompletion(**kwargs)
            parts: list[str] = []
            prompt_tokens = completion_tokens = 0
            async for chunk in response:
                choices = getattr(chunk, "choices", None) or []
                if choices:
                    delta = getattr(choices[0], "delta", None)
                    piece = getattr(delta, "content", None) if delta is not None else None
                    if piece:
                        parts.append(piece)
                        await stream_cb(piece)
                usage = getattr(chunk, "usage", None)
                if usage:
                    prompt_tokens = getattr(usage, "prompt_tokens", 0) or prompt_tokens
                    completion_tokens = getattr(usage, "completion_tokens", 0) or completion_tokens
            text = "".join(parts)
        else:
            response = await litellm.acompletion(**kwargs)
            text = response.choices[0].message.content or ""
            usage = getattr(response, "usage", None)
            prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0 if usage else 0
            completion_tokens = getattr(usage, "completion_tokens", 0) or 0 if usage else 0
    except ProviderError:
        raise
    except Exception as exc:
        message, retryable = friendly_error(exc, model)
        raise ProviderError(f"{message} (details: {_short_detail(exc)})", retryable=retryable) from exc

    cost = 0.0
    try:
        prompt_cost, completion_cost = litellm.cost_per_token(
            model=model, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens
        )
        cost = float(prompt_cost) + float(completion_cost)
    except Exception:
        cost = 0.0
    return Completion(
        text=text,
        model=model,
        prompt_tokens=int(prompt_tokens),
        completion_tokens=int(completion_tokens),
        cost=cost,
    )


async def complete(
    model: str,
    messages: list[dict[str, str]],
    *,
    provider: str | None = None,
    temperature: float = 0.2,
    max_tokens: int | None = None,
    json_mode: bool = False,
    stream_cb: StreamCallback = None,
    retries: int = 2,
) -> Completion:
    """Call a model. Retries with increasing delays on rate limits and timeouts."""
    if not model:
        raise ProviderError("No model is set for this agent. Pick one in Settings.")
    provider_name = provider or (model.split("/", 1)[0] if "/" in model else "openai")
    if provider_name not in registry.PROVIDERS:
        provider_name = "custom"
    config = registry.get(provider_name)
    uid = userdata.current_user_id()
    # Offline mode: the account asked for local models only. Check it before the
    # key, so a cloud model is refused even when no key is saved.
    if uid and userdata.offline_mode(uid):
        target = userdata.provider_base(uid, provider_name) or config.get("base_url") or ""
        if not is_local_url(target):
            raise ProviderError(
                "Offline mode is on for this account. Use the local model (Ollama) in Settings -> Local AI, "
                "or turn offline mode off.",
                retryable=False,
            )
    # An account can save its own key. It wins over the owner key for that account only.
    key = (userdata.provider_key(uid, provider_name) if uid else "") or secrets.get_key(provider_name)
    if config.get("needs_key", True) and not key:
        raise ProviderError(f"No API key for {config['label']}. Add one in Settings or in My model keys.")
    api_base = config["base_url"] or None
    if uid and userdata.provider_base(uid, provider_name):
        api_base = userdata.provider_base(uid, provider_name)
    # A provider may have a different base URL saved in the providers table (custom URL, proxies).
    try:
        from .. import db as _db

        stored = _db.query_one("SELECT base_url FROM providers WHERE name = ?", (provider_name,))
        if stored and stored.get("base_url"):
            api_base = stored["base_url"]
    except Exception:
        pass
    litellm_model = model
    if provider_name == "custom":
        # Custom providers are OpenAI-compatible endpoints. DevCrew model ids use the `custom/` prefix.
        litellm_model = "openai/" + (model[7:] if model.startswith("custom/") else model)

    last_error: ProviderError | None = None
    for attempt in range(retries + 1):
        try:
            return await _call_once(
                litellm_model, messages, provider=provider_name, api_key=key,
                api_base=api_base, temperature=temperature,
                max_tokens=max_tokens, json_mode=json_mode, stream_cb=stream_cb,
            )
        except ProviderError as exc:
            last_error = exc
            if not exc.retryable or attempt == retries:
                raise
            await asyncio.sleep(2 ** attempt)
    raise last_error or ProviderError("Model call failed")


async def complete_with_fallback(
    models: list[str],
    messages: list[dict[str, str]],
    **kwargs: Any,
) -> Completion:
    """Try each model in order until one answers."""
    errors: list[str] = []
    for candidate in [m for m in models if m]:
        try:
            return await complete(candidate, messages, **kwargs)
        except ProviderError as exc:
            errors.append(f"{candidate}: {exc}")
    raise ProviderError("All models failed: " + " | ".join(errors) if errors else "No model configured")


async def _check_key(client: Any, provider: str, base: str, key: str) -> None:
    """Prove that a key works when the provider lists models without one."""
    endpoint = registry.get(provider).get("check_endpoint")
    if not endpoint or not key or not base:
        return
    response = await client.get(base.rstrip("/") + str(endpoint), headers={"Authorization": f"Bearer {key}"})
    if response.status_code in (401, 403):
        message, _ = friendly_error(RuntimeError(f"HTTP {response.status_code} invalid key"), provider)
        raise ProviderError(f"{message} (details: HTTP {response.status_code} from {provider})")


async def list_models(provider: str, api_base: str | None = None, api_key: str | None = None) -> list[dict[str, Any]]:
    """Load the model list from the provider and mark free models."""
    import httpx

    config = registry.get(provider)
    base = (api_base or config["base_url"] or "").rstrip("/")
    if not base or not config["models_endpoint"]:
        return []
    key = api_key or secrets.get_key(provider)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            await _check_key(client, provider, base, key)
            response = await client.get(base + config["models_endpoint"], headers=headers)
            response.raise_for_status()
            data = response.json()
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(f"Could not load models: {_short_detail(exc)}") from exc

    if provider == "ollama":
        names = [item.get("name", "") for item in data.get("models", []) if item.get("name")]
        return [{"id": f"ollama/{name}", "free": True} for name in names]
    raw = data.get("data", data if isinstance(data, list) else [])
    models = []
    for item in raw:
        model_id = item.get("id") or item.get("name") if isinstance(item, dict) else str(item)
        if not model_id:
            continue
        qualified = registry.qualify_model(provider, model_id) if provider != "openrouter" else f"openrouter/{model_id}"
        models.append({"id": qualified, "free": registry.is_free(qualified)})
    models.sort(key=lambda m: (not m["free"], m["id"]))
    return models


async def test_connection(provider: str, model: str = "", api_base: str | None = None, api_key: str | None = None) -> dict[str, Any]:
    """Check that the key works: list models when possible, else a one-token call."""
    config = registry.get(provider)
    if provider == "ollama" or config["models_endpoint"]:
        models = await list_models(provider, api_base, api_key=api_key)
        if provider == "custom" or models:
            return {"ok": True, "detail": f"Connected. {len(models)} models found.", "models": len(models)}
    chosen = model or config["default_model"]
    if not chosen:
        raise ProviderError("Enter a model name first.")
    result = await complete(chosen, [{"role": "user", "content": "Reply with the word ok."}], max_tokens=5, retries=0)
    if not litellm_available():
        raise ProviderError("LiteLLM is not installed.")
    return {"ok": True, "detail": f"Connected. Reply: {result.text.strip()[:40]}", "models": 0}
