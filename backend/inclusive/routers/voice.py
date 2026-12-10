"""Voice: Whisper STT, Piper TTS (cached), voice commands, and the speech -> RAG tutor -> speech loop."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..config import settings
from ..db import get_db
from ..deps import current_user
from ..providers import speech
from ..providers.base import ProviderUnavailable
from ..services import tutor_service
from ..services.events import log_event
from .common import can_view, get_ready_doc

router = APIRouter(prefix="/api", tags=["voice"])
MAX_AUDIO = 10 * 1024 * 1024

COMMANDS = [
    (r"\b(open|go to|show)\s+(the\s+)?dashboard\b", "open_dashboard"), (r"\bnext question\b", "next_question"),
    (r"\bread (this|the) page\b|\bread aloud\b", "read_page"), (r"\bmake it simpler\b|\bsimplify\b", "make_simpler"),
    (r"\bexplain (this|it)\b", "explain_this"), (r"\b(open|go to)\s+(the\s+)?tutor\b", "open_tutor"),
    (r"\b(open|go to|start)\s+(the\s+)?practice\b", "open_practice"), (r"\b(open|go to|start)\s+learn( mode)?\b", "open_learn"),
    (r"\bstop (reading|speaking|audio)\b|\bbe quiet\b", "stop_audio"),
]


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    document_id: str | None = None
    element_id: str | None = None
    kind: str = Field(default="section", pattern="^(section|equation|graph|diagram|tutor)$")


class Command(BaseModel):
    text: str = Field(max_length=300)


@router.get("/voice/status")
def status(user=Depends(current_user)):
    return {"stt": speech.stt_status().dict(), "tts": speech.tts_status().dict(),
            "browser_fallback": "Browser speech synthesis/recognition is used by the interface when server voice is unavailable. Typing always works."}


@router.post("/voice/command")
def command(body: Command, user=Depends(current_user)):
    t = body.text.lower().strip()
    for pat, intent in COMMANDS:
        if re.search(pat, t):
            return {"intent": intent, "recognised": True}
    return {"intent": None, "recognised": False, "message": "That was not a known voice command, so it will be treated as a question."}


@router.post("/voice/transcribe")
async def transcribe(audio: UploadFile = File(...), user=Depends(current_user), db: Session = Depends(get_db)):
    data = await audio.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "The recording is too long (limit 10 MB).")
    if not data:
        raise HTTPException(422, "The recording is empty.")
    suffix = ".webm" if "webm" in (audio.content_type or "") else ".wav" if "wav" in (audio.content_type or "") else ".ogg"
    try:
        return speech.transcribe(data, suffix)
    except ProviderUnavailable as exc:
        raise HTTPException(503, {"message": "Speech recognition is not available on this server. Please type your question.", "setup": str(exc), "fallback": "browser_or_typed"})
    except Exception as exc:
        log_event(db, "error", "stt", "transcription failed", {"error": type(exc).__name__}, user.id)
        raise HTTPException(500, "The recording could not be transcribed. Please try again or type your question.")


def _speak(db: Session, text: str, doc_id, el_id, kind) -> models.AudioAsset:
    h = hashlib.sha256(text.encode()).hexdigest()
    st = speech.tts_status()
    existing = db.scalar(select(models.AudioAsset).where(models.AudioAsset.text_hash == h, models.AudioAsset.engine == (st.engine or "piper")))
    if existing and Path(existing.path).exists():
        return existing  # do not regenerate
    wav, meta = speech.synthesize(text)
    folder = settings.data_dir / "audio"; folder.mkdir(exist_ok=True)
    path = folder / f"{h[:32]}.wav"; path.write_bytes(wav)
    a = models.AudioAsset(document_id=doc_id, element_id=el_id, kind=kind, text_hash=h, text=text[:2000], engine=meta["engine"],
                          voice=meta.get("voice"), path=str(path), duration_seconds=meta.get("duration"))
    db.add(a); db.commit()
    return a


@router.post("/voice/speak")
def speak(body: Say, user=Depends(current_user), db: Session = Depends(get_db)):
    if body.document_id:
        get_ready_doc(db, user, body.document_id)
    try:
        a = _speak(db, body.text, body.document_id, body.element_id, body.kind)
    except ProviderUnavailable as exc:
        raise HTTPException(503, {"message": "Server text-to-speech is not available; the browser voice will be used.", "setup": str(exc), "fallback": "browser_tts"})
    return {"id": a.id, "url": f"/api/audio/{a.id}/file", "engine": a.engine, "voice": a.voice, "duration_seconds": a.duration_seconds}


@router.post("/voice/ask")
async def voice_ask(audio: UploadFile = File(...), doc_id: str = Form(...), mode: str = Form("standard"), user=Depends(current_user), db: Session = Depends(get_db)):
    """Speech -> Whisper -> text -> RAG tutor -> answer -> TTS (when available)."""
    doc = get_ready_doc(db, user, doc_id)
    heard = await transcribe(audio, user, db)
    cmd = command(Command(text=heard["text"]), user)
    if cmd["recognised"]:
        return {"transcript": heard["text"], "command": cmd["intent"]}
    answer = tutor_service.ask(db, user, doc, heard["text"], mode)
    out = {"transcript": heard["text"], "answer": answer}
    try:
        a = _speak(db, answer["answer"], doc.id, None, "tutor")
        out["audio"] = {"id": a.id, "url": f"/api/audio/{a.id}/file"}
    except ProviderUnavailable as exc:
        out["audio"] = None; out["tts_note"] = "Server text-to-speech unavailable; use the browser voice. " + str(exc)[:160]
    return out


@router.get("/audio")
def library(user=Depends(current_user), db: Session = Depends(get_db)):
    out = []
    for a in db.scalars(select(models.AudioAsset).order_by(models.AudioAsset.id.desc()).limit(200)):
        d = db.get(models.Document, a.document_id) if a.document_id else None
        if d is None or can_view(db, user, d):
            out.append({"id": a.id, "kind": a.kind, "document_id": a.document_id, "element_id": a.element_id, "engine": a.engine, "voice": a.voice,
                        "duration_seconds": a.duration_seconds, "created_at": a.created_at.isoformat(), "text": a.text[:200],
                        "url": f"/api/audio/{a.id}/file"})
    return out


@router.get("/audio/{asset_id}/file")
def audio_file(asset_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(models.AudioAsset, asset_id)
    if not a or not Path(a.path).exists():
        raise HTTPException(404, "Audio not found.")
    if a.document_id:
        d = db.get(models.Document, a.document_id)
        if d and not can_view(db, user, d):
            raise HTTPException(404, "Audio not found.")
    return FileResponse(a.path, media_type=a.mime)
