"""SpeechToTextProvider (faster-whisper) and TextToSpeechProvider (Piper). Browser TTS remains the UI fallback."""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from .base import ProviderUnavailable, Status

_whisper = None


def stt_status() -> Status:
    model = os.environ.get("STT_MODEL", "base.en")
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return Status("stt", "stt", False, f"whisper:{model}", "faster-whisper is not installed.",
                      "pip install faster-whisper  (downloads the Whisper model on first use). Typed input always works.")
    return Status("stt", "stt", True, f"whisper:{model}")


def transcribe(audio: bytes, suffix: str = ".webm") -> dict:
    global _whisper
    st = stt_status()
    if not st.available:
        raise ProviderUnavailable(f"{st.reason} {st.setup}")
    from faster_whisper import WhisperModel
    if _whisper is None:
        _whisper = WhisperModel(os.environ.get("STT_MODEL", "base.en"), device="auto", compute_type="int8")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(audio); path = f.name
    try:
        segs, info = _whisper.transcribe(path, vad_filter=True)
        text = " ".join(s.text.strip() for s in segs).strip()
    finally:
        Path(path).unlink(missing_ok=True)
    return {"text": text, "language": info.language, "engine": st.engine}


def tts_status() -> Status:
    exe = os.environ.get("PIPER_BIN") or shutil.which("piper")
    model = os.environ.get("PIPER_MODEL", "")
    setup = "Install Piper, download a voice (.onnx), then set PIPER_BIN (if not on PATH) and PIPER_MODEL=path/to/voice.onnx. The browser's speech synthesis is used meanwhile."
    if not exe:
        return Status("tts", "tts", False, "piper", "Piper executable not found.", setup)
    if not model or not Path(model).exists():
        return Status("tts", "tts", False, "piper", "PIPER_MODEL is not set or the file does not exist.", setup)
    return Status("tts", "tts", True, "piper", extra={"voice": Path(model).stem})


def synthesize(text: str) -> tuple[bytes, dict]:
    st = tts_status()
    if not st.available:
        raise ProviderUnavailable(f"{st.reason} {st.setup}")
    exe = os.environ.get("PIPER_BIN") or shutil.which("piper")
    try:
        proc = subprocess.run([exe, "--model", os.environ["PIPER_MODEL"], "--output_file", "-"],
                              input=text.encode("utf-8"), capture_output=True, timeout=120, check=True)
    except Exception as exc:
        raise ProviderUnavailable(f"Piper failed: {type(exc).__name__}") from exc
    wav = proc.stdout
    try:
        with wave.open(io.BytesIO(wav)) as w:
            dur = w.getnframes() / float(w.getframerate())
    except Exception:
        dur = None
    return wav, {"engine": "piper", "voice": st.extra.get("voice"), "duration": dur}
