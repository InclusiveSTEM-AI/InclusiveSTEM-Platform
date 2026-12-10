"""Small, dependency-free LLM client used by the document tutor.

Configuration is read from environment variables (see .env.example). No key is
required: callers must always have a local fallback. Errors are converted into
friendly exception types so the API can be honest about what happened without
ever exposing credentials.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    """Base class for LLM problems that are safe to report to the user."""


class LLMUnavailable(LLMError):
    """No credentials/configuration, or the endpoint cannot be reached."""


class LLMRateLimited(LLMError):
    """The provider rejected the request because of a rate/quota limit."""


class LLMAuthError(LLMError):
    """The provider rejected the configured key."""


def _first(*names: str) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def config() -> dict:
    """Return the resolved provider configuration (without the secret)."""
    key = _first("LLM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if not provider:
        provider = "anthropic" if (os.getenv("ANTHROPIC_API_KEY") and not os.getenv("OPENAI_API_KEY")) else "openai"
    if provider not in ("openai", "anthropic"):
        provider = "openai"
    default_model = "claude-3-5-haiku-latest" if provider == "anthropic" else "gpt-4o-mini"
    model = os.getenv("LLM_MODEL", "").strip() or default_model
    default_base = "https://api.anthropic.com" if provider == "anthropic" else "https://api.openai.com/v1"
    base = (os.getenv("LLM_BASE_URL", "").strip() or default_base).rstrip("/")
    # Local-first: an explicit LLM_BASE_URL on this machine (Ollama, llama.cpp, vLLM) needs no real API key.
    if not key and provider == "openai" and os.getenv("LLM_BASE_URL", "").strip() and \
            base.startswith(("http://localhost", "http://127.0.0.1", "http://[::1]", "http://host.docker.internal")):
        key = "local"
    return {
        "configured": bool(key),
        "provider": provider,
        "model": model,
        "base_url": base,
        "key": key,  # only used inside complete(); never serialised by status()
    }


def status() -> dict:
    """Safe, user-facing configuration summary."""
    cfg = config()
    return {
        "configured": cfg["configured"],
        "provider": cfg["provider"] if cfg["configured"] else None,
        "model": cfg["model"] if cfg["configured"] else None,
        "mode": "llm" if cfg["configured"] else "local-retrieval",
        "note": (
            "An LLM provider is configured. If a request fails, the tutor falls back to local document search."
            if cfg["configured"] else
            "No LLM API key is configured. The tutor uses local, extractive document search and clearly labels it as demo mode."
        ),
    }


def complete(system: str, user: str, max_tokens: int = 700, timeout: int = 40) -> str:
    """Call the configured provider and return plain text.

    Raises one of the LLMError subclasses so the caller can fall back with a
    helpful message. The API key is never included in exceptions.
    """
    cfg = config()
    if not cfg["configured"]:
        raise LLMUnavailable("No LLM API key is configured.")
    try:
        if cfg["provider"] == "anthropic":
            return _anthropic(cfg, system, user, max_tokens, timeout)
        return _openai(cfg, system, user, max_tokens, timeout)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise LLMAuthError("The LLM provider rejected the API key.") from exc
        if exc.code == 429:
            raise LLMRateLimited("The LLM provider rate limit was reached. Please wait and try again.") from exc
        raise LLMError(f"The LLM provider returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise LLMUnavailable("The LLM provider could not be reached.") from exc
    except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
        raise LLMError("The LLM provider returned an unexpected response.") from exc


def _openai(cfg: dict, system: str, user: str, max_tokens: int, timeout: int) -> str:
    body = {
        "model": cfg["model"],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        cfg["base_url"] + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['key']}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read())
    text = (data["choices"][0]["message"]["content"] or "").strip()
    if not text:
        raise LLMError("The LLM returned an empty answer.")
    return text


def _anthropic(cfg: dict, system: str, user: str, max_tokens: int, timeout: int) -> str:
    body = {
        "model": cfg["model"],
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    req = urllib.request.Request(
        cfg["base_url"] + "/v1/messages",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": cfg["key"],
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read())
    text = "".join(block.get("text", "") for block in data.get("content", [])).strip()
    if not text:
        raise LLMError("The LLM returned an empty answer.")
    return text
