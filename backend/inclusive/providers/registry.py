"""One place to ask 'what model capabilities are actually available right now?'"""
from __future__ import annotations

import llm as text_llm
from . import embedding, math_ocr, ocr, speech, vision
from .base import Status


def text_status() -> Status:
    s = text_llm.status()
    ok = bool(s.get("configured"))
    return Status("text-llm", "text", ok, f"{s.get('provider', '')}:{s.get('model', '')}".strip(":"),
                  "" if ok else "No text model configured; the tutor uses local extractive retrieval (labelled as such).",
                  "" if ok else "Run Ollama (`ollama pull qwen2.5:7b-instruct`) and set LLM_PROVIDER=openai, LLM_BASE_URL=http://localhost:11434/v1, LLM_MODEL=qwen2.5:7b-instruct, LLM_API_KEY=local.")


def all_status() -> list[dict]:
    items = [ocr.get_ocr().status(), math_ocr.status(), vision.status(), text_status(), embedding.status(), speech.stt_status(), speech.tts_status()]
    return [s.dict() for s in items]
