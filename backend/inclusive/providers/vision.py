"""VisionLanguageProvider: any OpenAI-compatible multimodal endpoint (Ollama, llama.cpp, vLLM).

Recommended local models: Qwen3-VL where hardware permits, Qwen2.5-VL 7B (or 3B) as practical fallback.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.request

from .base import ProviderUnavailable, Status

_CACHE = {"t": 0.0, "ok": False, "why": ""}


def _cfg():
    base = (os.environ.get("VISION_BASE_URL") or os.environ.get("LLM_BASE_URL") or "http://localhost:11434/v1").rstrip("/")
    return base, os.environ.get("VISION_MODEL", "").strip(), os.environ.get("VISION_API_KEY", "")


def status(force: bool = False) -> Status:
    base, model, _ = _cfg()
    setup = ("Run a local server such as Ollama (`ollama pull qwen2.5vl:7b`) and set VISION_MODEL=qwen2.5vl:7b "
             "(VISION_BASE_URL defaults to http://localhost:11434/v1).")
    if not model:
        return Status("vision", "vision", False, "", "VISION_MODEL is not set.", setup)
    if not force and time.time() - _CACHE["t"] < 30:
        ok, why = _CACHE["ok"], _CACHE["why"]
    else:
        try:
            urllib.request.urlopen(urllib.request.Request(base + "/models"), timeout=2).read(1)
            ok, why = True, ""
        except Exception as exc:
            ok, why = False, f"Could not reach {base}: {type(exc).__name__}"
        _CACHE.update(t=time.time(), ok=ok, why=why)
    return Status("vision", "vision", ok, model, why, "" if ok else setup)


def describe(png: bytes, prompt: str, max_tokens: int = 500) -> str:
    st = status()
    if not st.available:
        raise ProviderUnavailable(f"{st.reason} {st.setup}".strip())
    base, model, key = _cfg()
    b64 = base64.b64encode(png).decode()
    body = {"model": model, "temperature": 0.1, "max_tokens": max_tokens, "messages": [{"role": "user", "content": [
        {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}]}]}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=int(os.environ.get("VISION_TIMEOUT", "180"))) as r:
            data = json.loads(r.read())
    except Exception as exc:
        raise ProviderUnavailable(f"Vision model request failed: {type(exc).__name__}") from exc
    return (data["choices"][0]["message"]["content"] or "").strip()


ANALYSE_PROMPT = (
    "You are analysing one figure from a STEM document for a blind student. Reply with JSON only, no prose: "
    '{"kind":"graph|diagram|table|equation|photo|other","title":"","x_axis":"","y_axis":"","units":"",'
    '"series":[{"name":"","points":[[x,y]]}],"components":[""],"relationships":[""],"summary":""}. '
    "Only include data points you can actually read from the image; use [] when unsure. Never guess values.")


def analyse_figure(png: bytes) -> dict:
    raw = describe(png, ANALYSE_PROMPT)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ProviderUnavailable("The vision model did not return structured output.")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as exc:
        raise ProviderUnavailable("The vision model returned malformed JSON.") from exc
